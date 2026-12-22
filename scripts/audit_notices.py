#!/usr/bin/env python3
"""Check PubMed links to updates, corrections and withdrawals. No abstracts are saved."""

import argparse
import csv
import io
import sys
import time
from urllib.parse import urlencode
from urllib.request import urlopen
from xml.etree import ElementTree as ET

from catalog import DATA, read_table, require
from recheck_searches import NCBI

KINDS = {
    'ErratumFor',
    'ErratumIn',
    'RetractionOf',
    'RetractionIn',
    'ExpressionOfConcernIn',
    'ExpressionOfConcernFor',
    'UpdateOf',
    'UpdateIn',
    'CorrectedandRepublishedIn',
    'CorrectedandRepublishedFrom',
    'RepublishedIn',
    'RepublishedFrom',
    'PartialRetractionIn',
    'PartialRetractionOf',
    'Retracted and Republished Article',
    'Retracted Publication',
    'Retraction of Publication',
    'Published Erratum',
    'Corrected and Republished Article',
    'Expression of Concern',
}
FILE = DATA / 'review/notices.csv'


def extract(root, expected):
    findings = set()
    seen = set()
    for citation in root.findall('PubmedArticle/MedlineCitation'):
        key = citation.findtext('PMID')
        require(key and key not in seen, 'Missing or duplicate PubMed record')
        seen.add(key)
        for ref in citation.findall('CommentsCorrectionsList/CommentsCorrections'):
            if ref.get('RefType') in KINDS:
                findings.add((key, ref.get('RefType'), ref.findtext('PMID') or 'Unknown'))
        for record in citation.findall('Article/PublicationTypeList/PublicationType'):
            if record.text in KINDS:
                findings.add((key, record.text, 'Self'))
    require(seen == set(expected), 'PubMed batch incomplete')
    return findings


def fetch(batch):
    params = urlencode({'db': 'pubmed', 'retmode': 'xml', 'id': ','.join(batch)})
    for attempt in range(3):
        time.sleep(0.5)
        try:
            with urlopen(NCBI + 'efetch.fcgi?' + params, timeout=60) as response:
                return extract(ET.parse(response).getroot(), batch)
        except (OSError, ET.ParseError):
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def audit(pmids, collect=fetch):
    output = io.StringIO(newline='')
    writer = csv.writer(output, lineterminator='\n')
    writer.writerow(('pmid', 'notice_type', 'related_pmid'))
    results = set()
    for i in range(0, len(pmids), 40):
        results.update(collect(pmids[i : i + 40]))
    writer.writerows(sorted(results))
    return output.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    records = read_table(DATA / 'review/bibliography.csv')
    try:
        report = audit(sorted(x['pmid'] for x in records))
    except (OSError, ValueError, ET.ParseError) as error:
        print(f'Notice check incomplete ({error}).', file=sys.stderr)
        return 2
    if args.check:
        if report != FILE.read_text(encoding='utf-8'):
            print('Notice links changed. Review the affected papers.', file=sys.stderr)
            return 1
        print(f'Checked notice links on {len(records)} PubMed entries.')
    else:
        sys.stdout.write(report)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
