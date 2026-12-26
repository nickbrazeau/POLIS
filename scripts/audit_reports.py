#!/usr/bin/env python3
"""Check selected report-level aggregates, scope wording and public identifiers, without saving articles."""

import argparse
from datetime import date
import gzip
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
import zlib

from catalog import DATA, indexed, require
from materials import pubmed
from recheck_searches import TRIALS, request

FILE = DATA / 'review/report_checks.json'
OAI = 'https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/'
PAPERS = {
    'P0006': '25645025',
    'P0014': '25416753',
    'P0015': '27094330',
    'P0028': '30770534',
    'P0095': '7399693',
}
REGISTRY = {
    'P0018': 'NCT04106817',
    'P0019': 'NCT02918006',
    'P0020': 'NCT02071329',
    'P0035': 'NCT02525055',
    'P0052': 'NCT04372719',
}
COUNT_EVIDENCE = {
    'C026': ('PMID38729196', 'Randomized'),
    'C027': ('PMID38729196', 'Entered challenge'),
    'C034': ('PMID38193710', 'Challenged'),
    'C035': ('PMID36702771', 'Challenged'),
    'C061': ('PMID43010566', 'Challenged'),
}
WORD = re.compile(r'\bwild[ -]?type\b', re.I)


def article(key):
    params = dict(verb='GetRecord', identifier='oai:pubmedcentral.nih.gov:' + key, metadataPrefix='pmc')
    headers = {'Accept-Encoding': 'gzip, deflate', 'User-Agent': 'POLIS-bibliography/1.0'}
    time.sleep(0.6)
    with urlopen(Request(OAI + '?' + urlencode(params), headers=headers), timeout=70) as response:
        body = response.read()
        if response.headers.get('Content-Encoding') == 'gzip':
            body = gzip.decompress(body)
        elif response.headers.get('Content-Encoding') == 'deflate':
            body = zlib.decompress(body)
    root = ET.fromstring(body)
    for el in root.iter():
        el.tag = el.tag.rsplit('}', 1)[-1]
    require(
        root.find('.//error') is None and root.findtext('.//header/identifier') == params['identifier'],
        f'Article unavailable or misidentified {key}',
    )
    return root


def plain(node):
    return ' '.join(''.join(node.itertext()).split())


def paragraph(root, section, n):
    nodes = root.findall(f'.//sec[@id="{section}"]/p')
    require(len(nodes) >= n, 'Report locator no longer available')
    return plain(nodes[n - 1])


def study_table(root):
    result = {}
    for row in root.findall('.//table-wrap[@id="Tab1"]//tr'):
        values = [plain(n) for n in row.findall('td')]
        if values and values[0] in {'DEE2', 'DEE3', 'DEE4', 'DEE5'}:
            require(
                len(values) >= 8 and values[0] not in result and re.fullmatch('Pro[0-9]+', values[4]),
                'Check reported group columns',
            )
            result[values[0]] = dict(
                year=int(values[2]), protocol=values[4], people=int(values[6]), visits=int(values[7])
            )
    require(len(result) == 4, 'Incomplete published groups')
    return result


def counts(abstracts, first, second):
    def one(pattern, text):
        values = re.findall(pattern, text, re.I)
        require(len(values) == 1, 'Missing or ambiguous report count')
        return int(values[0])

    values = {
        'C026': one(r'(\d+) volunteers were enrolled and randomly assigned', abstracts['38729196']),
        'C027': one(r'(\d+) volunteers entered the challenge period', abstracts['38729196']),
        'C034': one(r'(\d+) participants \(.*?per cohort\) were challenged', first),
        'C035': one(r'of (\d+) participants given influenza', abstracts['36702771']),
        'C061': one(r'in total, (\d+) participants were randomly assigned', second),
    }
    require(
        re.search(
            r'were randomly assigned \([^)]*\), inoculated, and completed the study', second, re.I
        ),
        'Confirm the population exposed in the two-part report',
    )
    matches = re.findall(r'Part ([12]),\s*n\s*=\s*(\d+)', second, re.I)
    require([i for i, _ in matches] == ['1', '2'], 'Missing or repeated report partition')
    parts = [int(n) for _, n in matches]
    require(len(parts) == 2 and sum(parts) == values['C061'], 'Report partitions disagree')
    return values, parts


def live():
    ids = sorted({*PAPERS.values(), '38729196', '36702771'})
    abstracts = {pmid: summary for pmid, _, summary in pubmed(ids)}
    require(set(abstracts) == set(ids), 'Incomplete PubMed evidence')
    wording = {}
    for pid, pmid in PAPERS.items():
        require(WORD.search(abstracts[pmid]), f'{pid} published wording changed')
        wording[pid] = dict(source_id='PMID' + pmid, locator='PubMed abstract, terminology check')
    require(WORD.search(paragraph(article('7126195'), 'sec2', 1)), 'Methods wording changed')
    wording['P0038'] = dict(source_id='PMID29567461', locator='PMC7126195, Methods, sec2 paragraph 1')
    for pid, key in REGISTRY.items():
        record = request(
            TRIALS + '/' + key,
            {
                'fields': 'IdentificationModule,DescriptionModule,ArmsInterventionsModule,ConditionsModule'
            },
        )['protocolSection']
        require(record['identificationModule']['nctId'] == key, 'Unexpected registration')
        module_names = sorted(
            k for k, v in record.items() if WORD.search(json.dumps(v, ensure_ascii=False))
        )
        require(module_names, f'{key} registry wording changed')
        wording[pid] = dict(source_id=key, locator='ClinicalTrials.gov, ' + ', '.join(module_names))
    values, parts = counts(
        abstracts,
        paragraph(article('10865821'), 's2-1', 1),
        paragraph(article('13752422'), 'cpt70551-sec-0013', 1),
    )
    return dict(
        checked_on=date.today().isoformat(),
        wording=wording,
        counts=values,
        parts=parts,
        liu_table_1=study_table(article('4722633')),
    )


def validate_reports(d):
    report = d['report_checks']
    require(
        date.fromisoformat(report['checked_on']) <= date.fromisoformat(d['snapshot']['reviewed_utc']),
        'Report audit postdates the edition',
    )
    claims = indexed(d['counts'], 'claim_id')
    require(
        set(report['counts']) == COUNT_EVIDENCE.keys()
        and len(report['parts']) == 2
        and sum(report['parts']) == report['counts']['C061'],
        'Incomplete report count checks',
    )
    for k, number in report['counts'].items():
        row = claims.get(k, {})
        require(
            row.get('people') == number
            and (row.get('locator_source'), row.get('population')) == COUNT_EVIDENCE[k],
            f'{k} report count, population or locator source changed',
        )
    groups = indexed(d['dee_protocols'], 'label')
    hr = indexed(d['hr_vilage'], 'polis_id')
    require(groups.keys() == report['liu_table_1'].keys(), 'Published groups differ')
    for k, values in report['liu_table_1'].items():
        g = groups[k]
        require(
            g['polis_id'] in hr
            and values
            == dict(
                year=g['report_year'],
                protocol=g['duke_irb'],
                people=g['report_people'],
                visits=len(hr[g['polis_id']]['observed_days']),
            ),
            f'{k} published group or protocol mismatch',
        )
    refs = report['wording']
    prompts = {
        r['polis_id']: r
        for r in d['studies']
        if r['scope_check'] in ('Registry wording', 'Wild-type wording')
    }
    require(prompts.keys() == refs.keys(), 'Wording flags require precise evidence locators')
    for pid, entry in refs.items():
        require(
            entry['source_id'] in prompts[pid]['scope_sources'] and entry['locator'],
            f'{pid} untraceable wording source',
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        require(not args.output.exists(), 'Choose a new file')
        snapshot = live()
        args.output.parent.mkdir(exist_ok=True, parents=True)
        with args.output.open('x', encoding='utf-8') as f:
            f.write(json.dumps(snapshot, sort_keys=True, indent=2) + '\n')
        previous = json.loads(FILE.read_text()) if FILE.exists() else {}
        changes = [
            key
            for key in sorted(snapshot.keys() | previous.keys())
            if key != 'checked_on' and snapshot.get(key) != previous.get(key)
        ]
        print('Differences in evidence groups', changes)
        return int(bool(changes))
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError) as error:
        print('Report check incomplete.', str(error)[:160], file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
