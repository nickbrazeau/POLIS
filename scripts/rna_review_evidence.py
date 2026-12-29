"""Offline checks on pinned provenance objects. Only administrative fields leave these routines."""

from collections import Counter
import io
import json
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from catalog import indexed, require
from host_data import digest
from rna_resolution import tsv
from rna_study import arm_counts
import rna_watch as watch


def verify_objects(folder, rows):
    """Use digest names to avoid publishing local paths or redistributing article and patient data."""
    watch.check_private(folder)
    expected = {r['object_sha256'] for r in rows if r['object_sha256']}
    require({p.name for p in folder.iterdir()} == expected, 'Incomplete or extra source object')
    for tag in sorted(expected):
        require(re.fullmatch('[0-9a-f]{64}', tag) and digest(folder / tag) == tag, 'Source object changed')
    return len(expected)


def read_fields(workbook, tabs):
    """Read only named fields of authenticated, pinned workbooks. Resolve sheets by name and relationship."""
    with ZipFile(workbook) as book:

        def xml(key):
            return ET.fromstring(book.read('xl/' + key))

        relationships = {elem.get('Id'): elem.get('Target') for elem in xml('_rels/workbook.xml.rels')}
        ref = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
        paths = {
            el.get('name'): relationships[el.get(ref)] for el in xml('workbook.xml').findall('.//{*}sheet')
        }
        strings = [''.join(x.itertext()) for x in xml('sharedStrings.xml')]
        result = {}
        for name, fields in tabs.items():
            require(
                name in paths and re.fullmatch(r'worksheets/sheet\d+\.xml', paths[name]),
                'Missing source sheet',
            )
            table = {}
            for row in xml(paths[name]).findall('.//{*}row'):
                n = int(row.get('r'))
                require(n not in table, 'Duplicated worksheet row')
                cells = {}
                for cell in row.findall('{*}c'):
                    match = re.fullmatch(r'([A-Z]+)(\d+)', cell.get('r'))
                    require(match and int(match[2]) == n, 'Invalid cell reference')
                    col = match[1]
                    if col not in fields:
                        continue
                    value = cell.findtext('{*}v')
                    if value is None:
                        continue
                    require(
                        col not in cells and cell.find('{*}f') is None, 'Ambiguous or calculated source cell'
                    )
                    cells[col] = strings[int(value)] if cell.get('t') == 's' else value
                if cells:
                    table[n] = cells
            result[name] = table
        return result


def imperial(data, nasal, blood):
    """Check complete identifier/visit pairs within each source. Never transfer a trial across releases."""
    require(data[1] == {'A': 'Subject_ID', 'B': 'Time', 'D': 'sample'}, 'Unexpected figure workbook schema')

    def pairs(specimen):
        return Counter((row['A'], row['B']) for n, row in data.items() if n != 1 and row['D'] == specimen)

    nose = pairs('Nose swab')
    other = pairs('Blood')
    pairs_in_sdrf = Counter((x['Characteristics[individual]'], x['Factor Value[time]']) for x in nasal)
    blood_keys = {(x['Characteristics[individual]'], x['Characteristics[day]']) for x in blood}
    require(
        len(nose) == 119
        and len(other) == 146
        and len(data) == 531
        and set(nose.values()) == set(other.values()) == {2}
        and nose == pairs_in_sdrf
        and len(blood_keys) == 146
        and not (other.keys() & blood_keys),
        'Review companion figure linkage',
    )
    n = {i for i, _ in nose}
    b = {i for i, _ in other}
    require(
        len(n) == 18
        and len(b) == 19
        and len(n | b) == 27
        and sum(day == '0' for _, day in nose) == 17
        and {day for _, day in nose} == {'0', '1', '2', '3', '7', '10', '14'},
        'Review companion study populations',
    )
    return {
        'nasal_visit_matches': len(nose),
        'nasal_histories': len(n),
        'nasal_baselines': 17,
        'blood_visit_matches': 0,
        'blood_profiles': len(other),
        'parent_assignments': 0,
    }


def supplement(path, visits):
    with ZipFile(path) as archive:
        require(
            len(archive.namelist()) == 1 and archive.namelist()[0].endswith('.xlsx'),
            'Unexpected supplemental archive',
        )
        payload = io.BytesIO(archive.read(archive.namelist()[0]))
    x = read_fields(
        payload, {'Table S1': 'A', 'Table S5': 'ABCFJRS', 'Table S11': 'ACDEGMN', 'Table S12': 'AFI'}
    )
    inventory = x['Table S12']
    require(
        x['Table S1'][2]['A'] == inventory[271]['A'] == 'GSE217770'
        and inventory[271]['F'] == '371'
        and inventory[271]['I'].startswith('excluded')
        and inventory[389]['A'] == 'GSE102012'
        and inventory[389]['F'] == '384'
        and inventory[389]['I'].startswith('included'),
        'Review secondary accession decisions',
    )
    s5 = {n: r for n, r in x['Table S5'].items() if r.get('A') == 'GSE102012'}
    s11 = {n: r for n, r in x['Table S11'].items() if r.get('A') == 'GSE102012'}
    require(
        s5.keys() == set(range(1037, 1175)) and s11.keys() == set(range(2, 140)), 'Unexpected recording range'
    )
    for check in visits:
        day = 'Day' + check['day']
        arm = [r for r in s5.values() if r['J'] == day]
        period = [r for r in s11.values() if r['G'] == day]
        require(
            len(arm) == len(period) == 23
            and all(
                (r['B'], r['C'], r['F'], r['R'], r['S'])
                == (
                    'AS03',
                    'unadjuvanted',
                    'PBMC',
                    check['paired_before_qc_as03'],
                    check['paired_before_qc_plain'],
                )
                for r in arm
            )
            and all(
                (r['D'], r['E'], r['C'], r['M'], r['N'])
                == ('H5N1+AS03', 'H5N1', 'whole blood', check['period_profiles'], check['period_histories'])
                for r in period
            ),
            'Recheck source-specific comparison counts or specimen',
        )
    return {'s5_rows': len(s5), 's11_rows': len(s11), 'distinct_visits': len(visits)}


def clinical(capture, counts):
    """Read full clinical steps by group ID, not by array order or by matching totals."""

    def load(label):
        return json.loads((capture / label).read_bytes())

    safety = load('NCT01910519')['resultsSection']['adverseEventsModule']['eventGroups']
    require(
        all(
            [arm[field] for arm in safety] == [35, 15]
            for field in ('deathsNumAtRisk', 'seriousNumAtRisk', 'otherNumAtRisk')
        ),
        'Review VAX safety denominators',
    )
    by_name = {r['population']: r for r in counts if r['study'] == 'P0102'}

    def expect(name, vector):
        row = by_name[name]
        require(list(map(int, row['counts'].split('|'))) == vector, 'Review clinical counts for ' + name)

    flow = load('NCT03300050')['resultsSection']['participantFlowModule']
    groups = [x['id'] for x in flow['groups']]
    steps = indexed(flow['periods'][0]['milestones'], 'type')
    for name, label in (
        ('STARTED', 'Registry starts'),
        ('Received Treatment', 'Registry received treatment'),
        ('Received All Scheduled Treatments', 'Registry full course'),
        ('COMPLETED', 'Registry study completion'),
        ('NOT COMPLETED', 'Registry noncompletion'),
    ):
        part = indexed(steps[name]['achievements'], 'groupId')
        require(set(groups) == part.keys(), 'Inconsistent participant flow groups')
        expect(label, [int(part[g]['numSubjects']) for g in groups])
    for acc, arms in [
        ('SDY2354', ('ARM7782', 'ARM7774', 'ARM7785', 'ARM7775', 'ARM7777')),
        ('SDY2509', ('ARM8553', 'ARM8557', 'ARM8556', 'ARM8554', 'ARM8555')),
    ]:
        definitions = indexed(load(acc + '-design')['armOrCohorts'], 'armAccession')
        require(set(arms) <= definitions.keys(), 'Missing reported group')
        if acc == 'SDY2354':
            require(
                [definitions[k]['name'] for k in arms]
                == ['LAIV8-IIV5_Adj', 'LAIV8-IIV5', 'Placebo_3', 'IIV8_Adj', 'Placebo_5'],
                'Review human archive groups',
            )
        else:
            require(
                all(definitions[k]['name'].startswith(f'Group {i},') for i, k in enumerate(arms, 1)),
                'Study groups reordered',
            )
        shared = arm_counts(load(acc + '-demographics'), set(arms))
        expect(acc + ' human arms', [shared[k] for k in arms])
        total = load(acc + '-summary')['subjectsNumber']
        if acc == 'SDY2354':
            expect(acc + ' archive', [sum(shared.values()), total - sum(shared.values())])
        else:
            require(sum(shared.values()) == total, 'Archive size changed')
    for trial, idx, n in [('NCT02755948', 'FG002', 10), ('NCT04204993', 'FG000', 20)]:
        participant = load(trial)['resultsSection']['participantFlowModule']
        starts = indexed(participant['periods'][0]['milestones'], 'type')['STARTED']
        require(
            int(indexed(starts['achievements'], 'groupId')[idx]['numSubjects']) == n,
            'Changed upper bound for nasal assignment checks',
        )


def verify(capture, library, screen, evidence, visits, counts):
    """The capture must first pass watch.replay against the adjudicated edition."""
    n = verify_objects(library, [*screen, *evidence])
    registry = indexed(evidence, 'evidence')

    def artifact(key):
        return library / registry[key]['object_sha256']

    title = 'Fig6B,7C(H3N2_Challenge)'
    cells = read_fields(artifact('I-FIG'), {title: 'ABD'})[title]
    matched = imperial(cells, tsv(capture / 'imperial-sheet'), tsv(capture / 'imperial-blood'))
    pairs = supplement(artifact('S-TABLES'), visits)
    clinical(capture, counts)
    group = read_fields(artifact('C-17-DATA'), {'4d': 'BD', '4e': 'BD'})
    require(
        all(
            group[sheet][row][col].strip().casefold() == 'prime or boost'
            for sheet, row in [('4d', 4), ('4e', 20)]
            for col in 'BD'
        ),
        'Reassess the 17-donor source caption',
    )
    header = watch.header((capture / 'GSE102012').read_bytes())
    protocols = header['!Sample_extract_protocol_ch1']
    require(
        len(protocols) == 384 and all('whole blood' in s.lower() for s in protocols),
        'Reassess deposited assay specimen',
    )
    return dict(objects=n, imperial=matched, secondary=pairs, vax_whole_blood_fields=len(protocols))
