"""Small artificial metadata fixtures. No participant or specimen records are required."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import audit_metadata as audit
import audit_notices
from catalog import catalog, validate


class PublicMetadata(unittest.TestCase):
    def test_aggregate_output_excludes_row_values(self):
        rows = list(
            audit.geo_rows(
                [
                    b'^SAMPLE = GSM123456789\n',
                    b'!Sample_characteristics_ch1 = subject id: PrivateTestLabel\n',
                    b'!Sample_characteristics_ch1 = time point: baseline\n',
                    b'!Sample_characteristics_ch1 = irrelevant: withheld\n',
                    b'!Sample_supplementary_file = ftp://example.org/GSM123456789_date.CEL.gz\n',
                    b'!Sample_contact_name = discarded\n',
                ]
            )
        )
        self.assertNotIn('withheld', str(rows))
        self.assertNotIn('discarded', str(rows))
        out = audit.compare(rows, [], {'accession': 'GSE90732', 'hr_id': 'test', 'observations': 1})
        self.assertEqual((out['geo_only'], out['one_to_one']), (1, 0))
        self.assertNotRegex(json.dumps(out), 'PrivateTestLabel|GSM|CEL')
        with self.assertRaisesRegex(ValueError, 'Repeated characteristic'):
            list(
                audit.geo_rows(
                    [
                        b'^SAMPLE = GSM1',
                        b'!Sample_characteristics_ch1 = patient: a',
                        b'!Sample_characteristics_ch1 = patient: b',
                    ]
                )
            )

    def test_ambiguity_on_either_side_prevents_first_match(self):
        series = {'accession': 'GSE90732', 'hr_id': 'test', 'observations': 1}
        geo = {'key': 'GSM1', 'subject id': 'demo', 'time point': '24 hrs'}
        hr = {'geo_accession': 'GSM1', 'ID': 'demo', 'study_ID': 'test', 'timepoint': '1'}
        for n, m in [(1, 2), (2, 1), (2, 2)]:
            result = audit.compare([geo] * n, [hr] * m, series)
            self.assertEqual((result['one_to_one'], result['ambiguous_keys']), (0, 1))
            self.assertEqual((result['ambiguous_geo_rows'], result['ambiguous_hr_vilage_rows']), (n, m))
        bad = dict(hr, ID='different', timepoint='24', study_ID='other')
        result = audit.compare([geo], [bad], series)
        for key in ('label', 'time', 'group'):
            self.assertEqual(result[key + '_disagreements'], 1)
        for badtime in ('nan', None, 'none', 'inf'):
            result = audit.compare([geo], [dict(hr, timepoint=badtime)], series)
            self.assertEqual(result['time_disagreements'], 1)
        extra = audit.compare([], [hr], series)
        self.assertEqual(extra['hr_vilage_only'], 1)

    def test_group_nominal_time_and_multiple_measurements(self):
        group = audit.cohort({'virus': 'H1N1', 'subject': 'H1N1 DEE 4 subject 0'})
        self.assertEqual(group, 'GSE73072_H1N1_DEE4')
        with self.assertRaises(ValueError):
            audit.cohort({'virus': 'RSV', 'subject': 'H1N1 DEE4 subject 0'})
        self.assertIsNone(audit.cohort({'virus': 'RSV', 'subject': 'other'}))
        self.assertEqual(
            audit.keys({'title': 'RNA_12hours_subjectB', 'timepoint': 'Pre-challenge'}, 'GSE61754'),
            ('subjectB', 12, True),
        )
        rows = [{'key': str(i), 'subject id': 'demo', 'time point': 'baseline'} for i in range(3)]
        summary = audit.compare(rows, [], {'accession': 'GSE90732', 'hr_id': 'test', 'observations': 3})
        self.assertEqual(
            (summary['distinct_pairs'], summary['repeated_pairs'], summary['extra_rows']), (1, 1, 2)
        )

    def test_file_labels_check_both_directions_and_unmatched(self):
        def sample(i, name):
            return {
                'key': f'GSM{i}',
                'filenames': [f'GSM{i}_{name}.CEL.gz'],
                'virus': 'H3N2',
                'subject': 'H3N2 DEE2 subject 0',
                'time point': 'Baseline',
            }

        one, two, three = [sample(i, 'same') for i in range(1, 4)]
        self.assertEqual(audit.overlap([one], [two, three])['ambiguous'], 1)
        self.assertEqual(audit.overlap([one, two], [three])['ambiguous'], 2)
        multi = deepcopy(two)
        multi['filenames'].append('GSM2_second.CEL')
        self.assertEqual(audit.overlap([one], [multi, three])['ambiguous'], 1)
        self.assertEqual(audit.overlap([multi], [one])['multiple'], 1)
        result = audit.overlap(
            [one, sample(5, 'unknown'), {'key': 'GSM6', 'filenames': ['GSM6.CEL.gz']}], [two]
        )
        self.assertEqual(result['by_subset'], {'GSE73072_H3N2_DEE2': 1})
        self.assertEqual(
            (result['one_to_one'], result['generic'], result['unmatched_baseline']), (1, 1, 1)
        )

    def test_description_codes_and_mixed_titles(self):
        rows = [
            {'patient': 'synthetic', 'description': f'FR{i}_D0_bl_CD8', 'time [days]': '0'}
            for i in (1, 2)
        ]
        s = audit.external('GSE175551', rows)
        self.assertEqual((s['labels'], s['structured_labels_with_multiple_codes']), (2, 1))
        titles = [
            {'title': f'scATAC-seq of {time} PBMC from donor {label}'}
            for time, label in [('day3', 'flu0_1'), ('healthy', 'flu0_0'), ('healthy', 'other_0')]
        ]
        s = audit.external('GSE306525', titles)
        self.assertEqual((s['outside_title_filter'], s['missing_day'], s['complete_rows']), (1, 1, 1))
        self.assertEqual(audit.external('GSE299820', [{'title': 'uninterpreted'}])['complete_rows'], 0)

    def test_conflicting_days_and_groups_do_not_get_imputed(self):
        blood, nasal = audit.NOVA

        def make(site, group):
            return {
                'title': f'NOVA1_{site}_Phase_2_SD1_rehyb',
                'study date': 'SD2',
                'study group': group,
            }

        a, b = make('Blood', 'X'), make('N-Brush', 'Y')
        self.assertEqual(audit.external(blood, [a])['day_disagreements'], 1)
        self.assertEqual(audit.cross_series({blood: [a], nasal: [b]})['conflicting_groups'], 1)
        mixed = [b, make('N-Brush', 'X')]
        self.assertEqual(audit.cross_series({blood: [a], nasal: mixed})['ambiguous_groups'], 1)
        self.assertEqual(audit.external(nasal, mixed)['inconsistent_groups'], 1)
        self.assertEqual(audit.external(blood, [make('Blood', None)])['missing_group'], 1)

    def test_frozen_metadata_balance_and_aggregate_boundary(self):
        d = catalog()
        audit.validate_snapshot(d)
        c = d['metadata_audit']['concordance']
        self.assertEqual(sum(x['one_to_one'] for x in c.values()), 1896)
        self.assertEqual(c['GSE90732']['repeated_pairs'], 3)
        r = d['metadata_audit']['file_labels']['GSE52428']
        self.assertEqual((r['one_to_one'], r['unmatched_baseline']), (647, 2))
        for section, key, field in [
            ('concordance', 'GSE90732', 'geo_only'),
            ('file_labels', 'GSE52428', 'unmatched'),
            ('candidates', 'GSE306525', 'outside_title_filter'),
            ('concordance', 'GSE61754', 'key'),
        ]:
            bad = deepcopy(d)
            bad['metadata_audit'][section][key][field] = 99
            with self.assertRaises(ValueError):
                validate(bad)

    def test_publication_relationships_are_bidirectional_and_checked(self):
        xml = ET.fromstring("""<PubmedArticleSet><PubmedArticle><MedlineCitation>
         <PMID>1</PMID><Article><PublicationTypeList><PublicationType>Retracted Publication</PublicationType></PublicationTypeList></Article>
         <CommentsCorrectionsList><CommentsCorrections RefType="RetractionIn"><PMID>2</PMID></CommentsCorrections>
         <CommentsCorrections RefType="Cites"><PMID>3</PMID></CommentsCorrections></CommentsCorrectionsList>
         </MedlineCitation></PubmedArticle></PubmedArticleSet>""")
        self.assertEqual(
            audit_notices.extract(xml, ['1']),
            {('1', 'RetractionIn', '2'), ('1', 'Retracted Publication', 'Self')},
        )
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            audit_notices.extract(xml, ['1', '2'])
        xml.append(xml[0])
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            audit_notices.extract(xml, ['1'])


if __name__ == '__main__':
    unittest.main()
