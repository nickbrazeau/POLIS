#!/usr/bin/env python3
"""Optional Playwright test of the local catalog. No server, internet or test data required."""

import argparse
import csv
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CATALOG = (ROOT / 'catalog/index.html').as_uri()
DATA = json.loads((ROOT / 'catalog/polis.json').read_text(encoding='utf-8'))
METRICS = DATA['metrics']


def verify_sentinels(page):
    """Plain text stays escaped in HTML. Arithmetic-like labels stay text in CSV."""
    page.goto(CATALOG)
    assert page.evaluate("() => e('A & B')") == 'A &amp; B', 'HTML text escaping'
    cases = ['=1+1', '+2', '-3', '@label', 'A, "quoted" label', 'A & B']
    with page.expect_download() as download:
        page.evaluate("labels => writeCSV(labels.map(value => ({value})), 'labels')", cases)
    assert download.value.failure() is None
    with download.value.path().open(encoding='utf-8-sig', newline='') as handle:
        rows = [row['value'] for row in csv.DictReader(handle)]
    assert rows == ["'" + v for v in cases[:4]] + cases[4:], 'CSV text escaping'


def verify(page, width, deep=False):
    def tab(name):
        page.locator(f'#tabs [data-tab="{name}"]').click()
        assert page.locator('#tabs [aria-current]').get_attribute('data-tab') == name
        layout()

    def rows():
        return page.locator('#results tbody tr').count()

    def layout():
        report = page.evaluate(
            """() => {
          const dims = el => [el.scrollWidth, el.clientWidth]
          const selected = ['body','#tabs','.stats','#main','.tablebox','dialog[open]']
          return selected.map(k=>[k,document.querySelector(k)]).filter(([,el])=>el)
           .map(([k, el])=>[k, ...dims(el)]).filter(([,s,c])=>s>c+1)
        }"""
        )
        assert not report, (width, report)
        if page.locator('#search').count():
            assert page.locator('#search').get_attribute('placeholder') not in (
                None,
                '',
                'undefined',
                'null',
            )
        assert not page.locator('#results a[href^="undefined"], #results a[href=""]').count()

    def search(term):
        page.locator('#search').fill(term)

    def save(selector):
        with page.expect_download() as download:
            page.locator(selector).click()
        assert download.value.failure() is None
        return download.value.path()

    page.goto(CATALOG)
    layout()
    status = page.locator('#review-status')
    assert DATA['search_run']['finished_utc'][:10] in status.inner_text()
    assert f'{DATA["review_status"]["included"]:,} formal record inclusions' in status.inner_text()
    status.locator('summary').click()
    assert status.locator('dt:visible').count() == 6
    assert 'AI use and accountability' in status.inner_text()
    layout()
    status.locator('summary').click()
    assert rows() == len(DATA['studies'])
    if width > 900:
        page.locator('[data-sort="6"]').click()
        assert page.locator('th[aria-sort="ascending"]').count() == 1
        assert (
            str(min(x['year'] for x in DATA['studies'] if x['year']))
            in page.locator('#results tbody tr').first.inner_text()
        )
        page.locator('[data-sort="6"]').click()
        assert (
            str(max(x['year'] for x in DATA['studies'] if x['year']))
            in page.locator('#results tbody tr').first.inner_text()
        )
        page.locator('#reset').click()
    page.locator('[data-preset="documented"]').click()
    assert rows() == METRICS['dispositions']['Documented']
    page.locator('#filter5').select_option('Wild-type wording')
    assert rows() == METRICS['documented_by_scope']['Wild-type wording']
    page.locator('#reset').click()
    page.keyboard.press('Control+k')
    assert page.locator('#search').evaluate('el=>document.activeElement===el')
    for term in ['GSE299820', 'Barinthus', '38729196', 'NCT03883113', '10.1016/j.celrep.2025.116312']:
        search(term)
        assert page.locator('#results [data-open="P0013"]').count() == 1, term
    search('GSE299820')
    assert rows() == 1
    page.locator('#results [data-open="P0013"]').click()
    assert page.locator('#detail').is_visible()
    content = page.locator('#detailBody').text_content()
    assert all(v in content for v in ('145', '118', '114', '755', 'Dryad', 'PRJNA1273890'))
    assert all(v in content for v in ('2018-004015-49', 'Located', '39855249', 'Undetermined'))
    layout()
    page.keyboard.press('Escape')
    assert not page.locator('#detail').is_visible()
    search('ICPSR36365.v1')
    assert rows() == 1
    page.locator('#results [data-open="P0088"]').click()
    content = page.locator('#detailBody').text_content()
    assert all(v in content for v in ('193', '38', '189', 'Registration', 'Cytokines'))
    page.keyboard.press('Escape')
    for term in ['phs003204', 'GSE306525', 'PRJNA1311046', '41593234']:
        search(term)
        assert page.locator('#results [data-open="P0013"]').count() == 1, term
    search('Pro00006750')
    assert rows() == 1
    search('Pro00019238')
    assert page.locator('#results tr[data-pid="P0003"]').count() == 1
    search('absentstudy-000000')
    assert rows() == 0 and page.locator('#export').is_disabled()
    page.locator('.empty .linkbutton').click()
    assert rows() == len(DATA['studies'])
    page.locator('[data-preset="open"]').click()
    assert rows() == len(METRICS['open_datasets'])
    if deep:
        with save('#export').open(encoding='utf-8-sig', newline='') as handle:
            exported = list(csv.DictReader(handle))
        assert [r['accession'] for r in exported] == METRICS['open_datasets']
    tab('releases')
    assert rows() == len(DATA['releases'])
    for accession in METRICS['open_without_current_metadata']:
        search(accession)
        evidence = next(row for row in DATA['access'] if row['accession'] == accession)
        assert evidence['evidence_type'] in page.locator('#results').inner_text()
    search('GSE73072')
    page.locator('#results [data-open="P0001"]').first.click()
    assert 'Pro00006750' in page.locator('#detailBody').text_content()
    page.locator('#close').click()
    tab('collation')
    assert rows() == len(DATA['collation'])
    page.locator('#filter0').select_option('1')
    assert rows() == 1 and 'GSE73072' in page.locator('#results').text_content()
    if deep:
        with save('#export').open(encoding='utf-8-sig', newline='') as handle:
            result = list(csv.DictReader(handle))
        assert len(result) == 1 and result[0]['study_ids'] == 'P0001|P0002|P0003|P0004'
        assert result[0]['acceptance'] and result[0]['url'].startswith('https://')
    page.locator('#reset').click()
    page.locator('#filter1').select_option('Queued')
    assert rows() == METRICS['collation_status']['Queued']
    search('GSE90732')
    assert rows() == 1
    page.locator('#results [data-open="P0006"]').click()
    assert 'Data collation' in page.locator('#detailBody').text_content()
    page.locator('#close').click()
    tab('coverage')
    assert page.locator('#figure svg').is_visible()
    if deep:
        svg = ET.parse(save('#saveFig')).getroot()
        assert svg.tag == '{http://www.w3.org/2000/svg}svg'
        assert (
            svg.attrib['viewBox'] == ET.parse(ROOT / 'catalog/figure-1.svg').getroot().attrib['viewBox']
        )
        clipped = page.locator('#figure svg').evaluate(
            """s=>Array.from(s.querySelectorAll('text')).filter(t=>{
           const b=t.getBBox(), f=s.viewBox.baseVal
           return b.x<0||b.y<0||b.x+b.width>f.width||b.y+b.height>f.height
        }).map(t=>t.textContent)"""
        )
        assert not clipped, clipped
    tab('trials')
    assert rows() == len(DATA['trials'])
    page.locator('#filter0').select_option('Screened out')
    assert rows() == METRICS['trial_decisions']['Screened out']
    tab('archive')
    assert rows() == len(DATA['repository_screen'])
    page.locator('#filter0').select_option('DataCite')
    assert rows() == METRICS['database_hits']['DataCite']
    page.locator('#filter2').select_option('dc1')
    assert rows() == next(x['hits'] for x in DATA['queries'] if x['query_id'] == 'dc1')
    search('3799267_d10.v1')
    assert rows() == 1
    assert 'Alias' in page.locator('#results').text_content()
    if deep:
        with save('#export').open(encoding='utf-8-sig', newline='') as handle:
            result = list(csv.DictReader(handle))
        assert len(result) == 1 and result[0]['study_ids'] == 'P0006|P0020'
        assert result[0]['accession'] == '10.6084/m9.figshare.c.3799267'
        assert 'dc1' in result[0]['query_ids'].split('|')
    page.locator('#reset').click()
    page.locator('#filter1').select_option('Unresolved')
    assert rows() == METRICS['repository_decisions']['Unresolved']
    assert 'GSE64346' in page.locator('#results').text_content()
    page.locator('#reset').click()
    search('GSE306525')
    assert rows() == 1
    page.locator('#results [data-open="P0013"]').click()
    assert 'phs003204.v1.p1' in page.locator('#detailBody').text_content()
    page.locator('#close').click()
    tab('history')
    assert rows() == len(DATA['historical'])
    search('13475045')
    assert rows() == 1
    tab('sources')
    assert rows() == len(DATA['sources'])
    search('10.1038/s41591-026-04483-7')
    assert 'Papargyris' in page.locator('#results').text_content()
    tab('counts')
    assert rows() == len(DATA['counts'])
    page.locator('#filter2').select_option('P0015')
    assert rows() == sum('P0015' in r['study_ids'] for r in DATA['counts'])
    page.locator('#filter0').select_option('Challenged')
    assert rows() == 1
    assert 'Subset of C081' in page.locator('#results').inner_text()
    page.locator('#results summary').click()
    assert 'Receipt does not establish infection' in page.locator('#results').inner_text()
    layout()
    if deep:
        with save('#export').open(encoding='utf-8-sig', newline='') as handle:
            exported = list(csv.DictReader(handle))
        assert len(exported) == 1 and exported[0]['claim_id'] == 'C082'
        assert exported[0]['people'] == '71' and exported[0]['meaning']
    tab('studies')
    page.locator('#filter1').select_option('Assigned vaccine')
    assert rows() == sum(r['pathway'] == 'Assigned vaccine' for r in DATA['studies'])
    page.locator('#results [data-open="P0099"]').click()
    content = page.locator('#detailBody').inner_text()
    assert all(x in content for x in ('Assignment', 'Repeated observations', 'GSE230494', 'NCT04110366'))
    layout()
    page.keyboard.press('Escape')
    page.locator('#reset').click()
    search('p013')
    assert page.locator('#results [data-open="P0013"]').count() == 1
    tab('releases')
    page.locator('#filter1').select_option('Managed')
    assert rows() == sum(METRICS['managed_roles'].values())
    assert 'controlled access' in page.locator('#explanation').inner_text()
    page.locator('#filter0').select_option('Dataset')
    assert rows() == METRICS['dataset_access']['Managed']
    tab('methods')
    assert 'What screening involves' in page.locator('#results').inner_text()
    files = page.locator('#results a[href^="../"]').evaluate_all(
        'els => els.map(el => el.getAttribute("href"))'
    )
    assert {'../docs/protocol.md', '../data/review/README.md', '../docs/vaccination.md'} <= set(files)
    assert all((ROOT / 'catalog' / name).is_file() for name in files)
    assert f'{DATA["review_status"]["workload"]["screen"]["readings"]:,}' in page.locator('#results').inner_text()
    if deep:
        with save('#savePopulations').open(encoding='utf-8-sig', newline='') as handle:
            assert list(csv.DictReader(handle)) == DATA['populations']
        assert json.loads(save('#saveJSON').read_text(encoding='utf-8')) == DATA
        with save('#saveQueries').open(encoding='utf-8-sig', newline='') as handle:
            queries = list(csv.DictReader(handle))
        assert queries == [{**r, 'hits': str(r['hits'])} for r in DATA['queries']]
        page.locator('#results [data-tab="archive"]').click()
        assert rows() == len(DATA['repository_screen'])
    page.goto(CATALOG + '#P007')
    page.locator('#detail[open]').wait_for()
    assert page.locator('#drawerid').inner_text().startswith('P0007')
    page.locator('#close').click()
    page.goto(CATALOG + '#P0007')
    page.locator('#detail[open]').wait_for()
    assert 'PROMETHEUS' in page.locator('#detailHeading').inner_text()
    assert 'Recruited' in page.locator('#detailBody').inner_text()
    assert 'Genetic analysis' in page.locator('#detailBody').inner_text()
    page.locator('#close').click()
    if deep:
        page.goto(CATALOG)
        tab('studies')
        for study in DATA['studies']:
            key = study['polis_id']
            page.locator(f'#results button[data-open="{key}"]').click()
            assert page.locator('#detailHeading').inner_text() == study['name']
            body = page.locator('#detailBody').inner_text()
            assert 'undefined' not in body and 'null ·' not in body
            assert not page.locator('#detailBody a[href=""]').count()
            assert page.locator('#detailBody a[href^="https://"]').count() >= 1
            page.keyboard.press('Escape')


def verify_figure_spacing(page):
    """Check text widths after font selection, including the vaccine study names."""
    page.goto((ROOT / 'catalog/figure-1.svg').as_uri())
    collisions = page.evaluate("""() => {
        const all = [...document.querySelectorAll('text')];
        const labels = all.map(el => ({
            label: el.textContent, line: el.getAttribute('y'), box: el.getBBox()
        }));
        return labels.slice(1).flatMap((b, i) => {
            const a = labels[i];
            const gap = b.box.x - a.box.x - a.box.width;
            return a.line === b.line && gap < 3 ? [[a.label, b.label, gap]] : [];
        });
    }""")
    assert not collisions, collisions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--channel', default='chrome', help='Chrome by default. Use chromium for bundled browser.'
    )
    parser.add_argument(
        '--sentinels-only', action='store_true', help='Check text handling and export only'
    )
    args = parser.parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=args.channel, headless=True)
        for w, h in [(1390, 946), (950, 800), (768, 900), (390, 844), (320, 700)]:
            issues = []
            context = browser.new_context(
                viewport={'width': w, 'height': h}, offline=True, accept_downloads=True
            )
            page = context.new_page()
            page.set_default_timeout(4500)
            page.on('pageerror', lambda err: issues.append(str(err)))
            page.on('console', lambda msg: issues.append(msg.text) if msg.type == 'error' else None)
            page.on(
                'request',
                lambda req: issues.append(req.url) if req.url.startswith(('http:', 'https:')) else None,
            )
            if w == 1390:
                verify_sentinels(page)
            if not args.sentinels_only:
                if w == 1390:
                    verify_figure_spacing(page)
                verify(page, w, deep=w == 1390)
            assert not issues, issues
            print(f'Passed offline browser checks at {w} × {h}.', flush=True)
            context.close()
            if args.sentinels_only:
                break
        browser.close()


if __name__ == '__main__':
    main()
