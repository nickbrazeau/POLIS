#!/usr/bin/env python3
"""Optional Playwright test of the local catalog. No server, internet or test data required."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_form
import screening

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


def verify_reader(page):
    """Exercise the private form with synthetic text. No actual votes or local caches are used."""
    # The public JSON omits voting ledgers. Make a fresh, explicitly unread shortlist for this test.
    fixture = {**DATA, 'decisions': [], 'title_screen': [], 'reviewers': []}
    rows = [
        dict(row, edition=DATA['snapshot']['version'], title='Example </script><b>report</b>',
             summary='Artificial summary', retrieved_utc='2026-12-24T12:00:00Z', text_status='Available')
        for row in list(screening.worksheet(fixture, 'QA1'))[:2]
    ]
    linked = reading_form.public_records(DATA)
    with TemporaryDirectory() as tmp:
        form = Path(tmp) / 'example.html'
        form.write_text(reading_form.page(rows, linked), encoding='utf-8')

        def choices():
            return page.locator('input[type=radio]').evaluate_all('els => els.map(el => el.value)')

        def verify_linked(row):
            shown = page.locator('#linkedRecords a').evaluate_all(
                'els => els.map(el => [el.textContent, el.getAttribute("href")])'
            )
            assert shown == [[name + ' ↗', url] for name, url in linked[screening.record_key(row)]], shown

        page.goto(form.as_uri())
        assert page.locator('#heading').inner_text() == 'Full evidence'
        assert page.locator('#title').inner_text() == rows[0]['title']
        assert not page.locator('#title b').count()
        assert page.locator('#download').is_disabled()
        assert page.locator('#questions li:visible').count() == 4
        assert 'the other reader' in page.locator('#guidance').inner_text()
        assert choices() == list(screening.OPTIONS['full'])
        assert page.locator('#reason option[value="inseparable_arm"]').count() == 1
        verify_linked(rows[0])
        page.locator('input[value="include"]').check()
        page.locator('#locator').fill('=1+2')
        assert page.locator('#download').is_disabled()
        assert 'letter or number' in page.locator('#hint').inner_text()
        note = 'Abstract, "results" paragraph'
        page.locator('#locator').fill(note)
        page.reload()
        assert page.locator('#locator').input_value() == note
        assert page.locator('input[value="include"]').is_checked()
        assert page.locator('#count').inner_text() == '1 of 2 complete'

        def download():
            with page.expect_download() as event:
                page.locator('#download').click()
            path = event.value.path()
            assert 'Artificial summary' not in path.read_text()
            votes = screening.read_decisions(path, worksheet=True, edition=rows[0]['edition'])
            # The browser dates a decision today, which can be later than the edition.
            screening.reconcile(fixture, votes, as_of=screening.utc_day())
            return votes

        votes = download()
        assert len(votes) == 1 and votes[0]['locator'] == note
        page.locator('#next').click()
        verify_linked(rows[1])
        page.locator('input[value="exclude"]').check()
        page.locator('#reason').select_option('duplicate')
        page.locator('#locator').fill('Synthetic record')
        assert page.locator('#count').inner_text() == '1 of 2 complete'
        page.locator('#duplicate_database').fill('PubMed')
        page.locator('#duplicate_identifier').fill(rows[0]['identifier'])
        assert page.locator('#count').inner_text() == '2 of 2 complete'
        assert download()[1]['duplicate_identifier'] == rows[0]['identifier']
        page.locator('input[value="unclear"]').check()
        new = download()[1]
        assert new['reason'] == new['duplicate_database'] == new['duplicate_identifier'] == ''
        assert page.evaluate('document.body.scrollWidth <= document.body.clientWidth')
        # The third reader is told about the disagreement, so that advice does not apply.
        form.write_text(reading_form.page([dict(rows[0], role='adjudicator')], linked), encoding='utf-8')
        page.reload()
        assert 'the other reader' not in page.locator('#guidance').inner_text()
        # A different reviewer or stage must always start with a separate, empty draft.
        for second in (dict(rows[0], reviewer='QA2'), dict(rows[0], stage='screen')):
            form.write_text(reading_form.page([second], linked), encoding='utf-8')
            page.reload()
            assert page.locator('#download').is_disabled() and not page.locator('#locator').input_value()
        # A first screen shows the title and summary alone.
        assert page.locator('#heading').inner_text() == 'Initial screening'
        assert choices() == list(screening.OPTIONS['screen'])
        assert not page.locator('#reason option[value="inseparable_arm"]').count()
        assert page.locator('#questions').is_hidden() and page.locator('#linked').is_hidden()


def verify_controlled_review(page, width):
    """Every study, disclosure and segment is local and readable on a small screen."""
    page.goto((ROOT / 'catalog/controlled-quality.html').as_uri())
    def layout():
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth+1'), width
        assert not page.locator('[href=""]').count()
    layout()
    with (ROOT / 'catalog/controlled-shortlist.csv').open(encoding='utf-8', newline='') as f:
        shortlist = list(csv.DictReader(f))
    assert page.locator('.papers article').count() == len(shortlist) == 3
    for r in shortlist:
        card = page.locator('article#' + r['polis_id'])
        assert card.locator('.metric strong').inner_text() == r['repeat_contributors']
        assert card.locator('h3 a').get_attribute('href') == r['url']
        assert r['file_check'] in card.locator('.file-evidence').inner_text()
        assert card.locator('.links a').last.get_attribute('href') == r['registry_url']
        card.locator('summary').click()
        assert r['first_posted'] in card.inner_text() and r['check'] in card.inner_text()
        assert r['reporting_limit'] in card.inner_text()
        assert card.locator('details a').first.get_attribute('href') == r['comparison_url']
    assert 'Untested' in page.locator('#retrieval .empty').inner_text()
    for i, (found, n) in enumerate([(16,16), (3,3), (4,4), (3,3), (20,21), (44,45)]):
        r = page.locator('.track').nth(i)
        assert r.locator('.bar i').count() == n
        assert r.locator('.bar i.gap').count() == n-found
        assert r.locator('strong').inner_text() == f'{found}/{n}'
    page.locator('#selection summary').click()
    page.locator('#retrieval summary').click()
    assert 'missing preprint' in page.locator('#retrieval').inner_text()
    assert page.locator('#conflicts tbody tr').last.locator('td').all_inner_texts()==['72','18','123','213']
    layout()
    for href in page.locator('a[href]').evaluate_all("els => els.map(el=>el.getAttribute('href'))"):
        target = urlsplit(href)
        if target.scheme:
            assert target.scheme == 'https' and target.hostname, href
        elif target.path:
            dest = (ROOT / 'catalog' / target.path).resolve()
            assert ROOT in dest.parents and dest.is_file(), href
            if target.fragment:
                assert dest.suffix == '.md', href
                headings = {line.lstrip('# ').lower().replace(' ', '-')
                            for line in dest.read_text(encoding='utf-8').splitlines() if line.startswith('#')}
                assert target.fragment in headings, href
        else:
            assert target.fragment and page.locator('[id="' + target.fragment + '"]').count() == 1, href


def verify_outcomes(page, width):
    """Keep historical filters separate and make the actual analysis easy to find and export."""
    page.goto(CATALOG + '#bias')
    assert page.locator('#tabs [aria-current]').get_attribute('data-tab') == 'bias'

    def count(n):
        assert int(page.locator('#counter b').inner_text()) == n

    count(31)
    page.locator('#filter1').select_option('Original infection panel')
    count(19)
    page.locator('#filter0').select_option('Infection only')
    count(18)
    page.locator('#filter1').select_option(index=0)
    count(21)
    page.locator('#search').fill('40966076')
    count(1)
    results = page.locator('#results')
    assert 'Placebo only' in results.inner_text() and 'Infection only' in results.inner_text()
    assert results.locator('a[href="risk-of-bias.html#C174"]').count() == 1
    assert 'Indeterminate' in results.inner_text()
    if width == 1390:
        with page.expect_download() as event:
            page.locator('#export').click()
        with event.value.path().open(encoding='utf-8-sig', newline='') as handle:
            row, = csv.DictReader(handle)
        assert (row['pmid'], row['result_code'], row['repeat_people']) == ('40966076', 'I', '')
        assert row['parent_design'] == 'Randomized vaccine trial'
        assert row['study_ids'] == 'P0013'
    page.locator('#reset').click()
    page.locator('#filter1').select_option('Earlier shortlist')
    count(3)
    page.locator('#filter2').select_option('Some concerns')
    count(3)
    page.locator('#tabs [data-tab="review"]').click()
    page.locator('#search').fill('40966076')
    page.locator('#filter13').select_option('Infection only')
    count(1)
    assert 'Repeat count unresolved' in results.inner_text()
    page.locator('#tabs [data-tab="files"]').click()
    page.locator('#search').fill('GSE299820')
    assert 'No verified numeric link' in results.inner_text()
    page.goto(CATALOG + '#P0013')
    assert page.locator('#detail').is_visible()
    assert 'Placebo only' in page.locator('#detailBody').inner_text()
    assert 'Monitoring subset across both groups' in page.locator('#detailBody').inner_text()
    page.locator('#close').click()

    path = (ROOT / 'catalog/risk-of-bias.html').as_uri()
    page.goto(path)

    def reviewed(n):
        assert page.locator('#results article:visible').count() == n
        assert page.locator('#count').inner_text().startswith(str(n) + ' of 31 ')
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'), width

    reviewed(31)
    page.locator('#panel').select_option('Core')
    reviewed(25)
    page.locator('#panel').select_option('infection')
    reviewed(19)
    page.locator('#exposure').select_option('I')
    reviewed(18)
    page.locator('#grade').select_option('H')
    reviewed(1)
    page.locator('#query').fill('40966076')
    reviewed(0)
    assert page.locator('#empty').is_visible()
    page.locator('.callout [href="#C174"]').click()
    case = page.locator('article:has(#C174) details.case[open]')
    case.wait_for(state='visible')
    reviewed(31)
    assert 'Repeat count unresolved' in case.inner_text()
    assert 'Table S1' in case.inner_text() and '21 single-cell RNA samples' in case.inner_text()
    assert 'Four vaccinated comparators' in case.inner_text()
    assert case.locator('.domains li').count() == 6
    case.locator('.inner summary').first.click()
    assert case.locator('tbody tr:visible').count() == 12
    page.locator('#query').fill('P0013')
    reviewed(2)
    page.locator('#query').fill('FLU010 40966076')
    reviewed(1)
    page.locator('#reset').click()
    page.locator('#priority').select_option('Verify first')
    reviewed(2)
    page.locator('#reset').click()
    page.locator('#toggle').click()
    assert page.locator('.case[open]').count() == 31
    page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
    assert page.locator('.case tbody tr:visible').count() == 330
    assert page.locator('.domains li:visible').count() == 186
    reviewed(31)
    page.locator('#toggle').click()
    assert page.locator('.case[open]').count() == 0
    page.goto(path + '#viral-load')
    assert page.locator('.assays li:visible').count() == 11
    section = page.locator('section:has(#viral-load)')
    assert '3,179' in section.inner_text()
    assert section.locator('a[href="flu010-annotations.csv"]').count() == 1
    assert '44 submitted records' in section.inner_text()
    page.goto(path + '#J048')
    clarified = page.locator('article:has(#J048) details.case[open]')
    clarified.wait_for(state='visible')
    assert '20% threshold' in clarified.text_content()


def verify_linkage(page, width):
    """The clinical ledger works from a local file and resolves a mixed release to one cohort."""
    path = (ROOT / 'catalog/linkage.html').as_uri()
    page.goto(path)

    def count(display):
        assert page.locator('#total').inner_text() == display, page.locator('#total').inner_text()
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'), width
        assert not page.locator('a[href=""]').count()

    count('215 of 215 resources')
    page.locator('#scope').select_option('collection')
    count('19 of 215 resources')
    assert page.locator('.entry').count() == 15
    page.locator('#next').click()
    assert page.locator('.entry').count() == 4
    page.locator('#back').click()
    page.locator('#scope').select_option('positive')
    count('4 of 215 resources')
    assert page.locator('#walters .day').count() == 4
    assert '245 of 296 visits' in page.locator('#walters').inner_text()
    note = page.locator('.bridge details').filter(has_text='Why keep the zeros separate?')
    note.locator('summary').click()
    assert '148 qRT-PCR samples' in note.inner_text()
    assert '12 zero-coded visits' in note.inner_text()
    assert note.locator('a').first.get_attribute('href').endswith('.pdf#page=8')
    count('4 of 215 resources')
    note.locator('summary').click()
    page.locator('#dukeView').click()
    assert page.locator('#duke').is_visible() and page.locator('#walters').is_hidden()
    assert '12 of 33 numeric titers' in page.locator('#duke').inner_text()
    page.locator('#dayView').click()
    assert page.locator('#duke').is_hidden() and page.locator('#walters').is_visible()
    assert '266 same-day matches · 257 strict' in page.locator('#list').inner_text()
    assert '284 same-day matches · 284 strict' in page.locator('#list').inner_text()
    assert '355 linked' in page.locator('#list').inner_text()
    assert '82 baseline samples' in page.locator('#list').inner_text()
    page.locator('#decision').select_option('Linked subset')
    count('1 of 215 resources')
    assert page.locator('.entry').get_attribute('data-key') == 'GSE73072'
    page.locator('.entry a[href="#P0002"]').click()
    page.locator('[data-key="P0002"]').wait_for()
    count('1 of 1,215 records')
    assert not page.locator('#list .linked').count()
    assert 'cannot be reused' in page.locator('#list').inner_text()
    page.locator('#reset').click()
    count('1,215 of 1,215 records')
    page.locator('#query').fill('FLU010 40966076')
    count('1 of 1,215 records')
    assert page.locator('.entry').get_attribute('data-key') == 'P0013'
    assert 'placebo only' in page.locator('#list').inner_text()
    page.locator('#query').fill('unknown-identifier')
    count('0 of 1,215 records')
    assert page.locator('#empty').is_visible()
    page.locator('#reset').click()
    page.locator('#scope').select_option('positive')
    count('3 of 1,215 records')
    page.locator('#decision').select_option('Linked by study day')
    count('1 of 1,215 records')
    assert page.locator('.entry').get_attribute('data-key') == 'P0016'
    for series in ('GSE253685', 'GSE253686'):
        assert page.locator('.entry a[href="#' + series + '"]').count() == 1
    page.locator('#series').click()
    count('215 of 215 resources')
    page.locator('#query').fill('GSE61754')
    count('1 of 215 resources')
    assert 'any-shedding' in page.locator('#list').inner_text()
    page.goto(path + '#GSE159884')
    page.locator('[data-key="GSE159884"]').wait_for()
    count('1 of 215 resources')
    assert page.locator('.entry a[href="#P0552"]').count() == 1
    page.goto(path + '#10.5281%2Fzenodo.14719593')
    page.locator('[data-key="10.5281/zenodo.14719593"]').wait_for()
    assert 'binary' in page.locator('#list').inner_text()
    page.goto(CATALOG + '#files')
    page.locator('#search').fill('GSE73072')
    assert '118 scheduled follow-up pairs' in page.locator('#results').inner_text()
    assert '9 numeric pairs with matching reported hours' in page.locator('#results').inner_text()
    assert page.locator('#results a[href="linkage.html#GSE73072"]').count() == 1
    page.locator('#search').fill('GSE253685')
    assert '266 same-day PBMC matches' in page.locator('#results').inner_text()


def verify_citation_queue(page, width):
    """The self-contained queue must work with no network or earlier tab."""
    page.goto((ROOT / 'catalog/citation-queue.html').as_uri())
    work = DATA['citation_search']['workload']
    total = work['all']['queue']
    multiple = work['two_seeds']['queue']

    def check(count):
        assert page.locator('#results').inner_text() == f'{count:,} of {total:,} records'
        assert page.locator('#rows tr').count() == min(count, 25)
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth+1'), width

    check(total)
    for key,n in [('metadata only',30430),('unavailable',2),('detailed review',692),
                  ('paired screen',2585),('unclear',435),('candidate',9)]:
        page.locator('#stage').select_option(key)
        check(n)
    assert 'controls only' in page.locator('#rows').inner_text()
    assert 'reused participant evidence' in page.locator('#rows').inner_text()
    page.locator('#term').fill('HCA02')
    check(1)
    assert '1200844' in page.locator('#rows').inner_text()
    page.locator('#term').fill('')
    if width == 1390:
        with page.expect_download() as result:
            page.locator('#review-download').click()
        with result.value.path().open(encoding='utf-8-sig',newline='') as f:
            clipped=list(csv.DictReader(f))
        with (ROOT / 'catalog/controlled-candidates.csv').open(encoding='utf-8',newline='') as f:
            flags=list(csv.DictReader(f))
        assert [(r['assessment'],r['basis']) for r in clipped] == [
            (r['assessment'],r['disposition']) for r in flags]
    page.locator('#reset').click()
    check(total)
    page.locator('#next').click()
    assert page.locator('#range').inner_text().startswith('Showing 26–50')
    page.locator('#prev').click()
    first = page.locator('#rows tr').first
    first.locator('summary').click()
    seed = first.locator('details a').first.inner_text()
    pmid = first.locator('td a').first.inner_text()
    page.locator('#term').fill(pmid)
    page.locator('#seed').fill(seed)
    check(1)
    page.locator('#seed').fill('0')
    check(0)
    assert page.locator('#download').is_disabled()
    page.locator('#reset').click()
    page.locator('#singleCount').click()
    check(total - multiple)
    page.locator('#multipleCount').click()
    check(multiple)
    page.locator('#route').select_option('citation only')
    check(work['two_seeds']['new_queue'])
    page.locator('#direction').select_option('forward')
    page.locator('#provider').select_option('europe')
    with (ROOT / 'catalog/citation-queue.csv').open(encoding='utf-8', newline='') as f:
        queue = list(csv.DictReader(f))
    selected = [r for r in queue if int(r['seeds']) >= 2 and r['retrieval'] == 'citation only'
                and r['backward'] == '0' and r['icite'] == '0']
    assert selected
    check(len(selected))
    if width == 1390:
        for expected in (selected, queue):
            with page.expect_download() as result:
                page.locator('#download').click()
            with result.value.path().open(encoding='utf-8-sig', newline='') as handle:
                assert list(csv.DictReader(handle)) == expected
            page.locator('#reset').click()
        doi = next(r['doi'] for r in queue if r['doi'] and not r['pmid'])
        page.locator('#term').fill('https://doi.org/' + doi)
        check(sum(doi in (r['target']+' '+r['doi']).lower() for r in queue))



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
    assert f'{DATA["review_status"]["included"]:,} included' in status.inner_text()
    status.locator('summary').click()
    assert status.locator('dt:visible').count() == 7
    assert 'AI agents made the decisions. No person has checked them.' in status.inner_text()
    layout()
    status.locator('summary').click()
    active = [row for row in DATA['reading_list'] if row['reading_order']]
    kinds = Counter(row['exposure'] for row in active)
    tracks = Counter(row['track'] for row in DATA['reading_list'])
    assert page.locator('#tabs [aria-current]').get_attribute('data-tab') == 'phases'
    assert page.locator('#tabs button').first.get_attribute('data-tab')=='phases'
    assert page.locator('#filter0').input_value()=='Conservative set'
    assert int(page.locator('#counter b').inner_text())==sum(r['conservative']=='yes' for r in DATA['phase_review'])
    tab('shortlist')
    assert page.locator('#tabs [aria-current]').get_attribute('data-tab') == 'shortlist'
    assert rows() == len(active) == 13
    assert page.locator('#reset').is_disabled()
    assert 'GSE73072' in page.locator('#results tbody tr').first.inner_text()
    assert 'Paper · set aside' in page.locator('#results tbody tr').first.inner_text()
    page.locator('#filter2').select_option('set aside')
    assert rows() == sum(r['report_check']=='set aside' for r in active)
    page.locator('#reset').click()
    page.locator('#filter3').select_option('Paired support')
    assert rows() == sum(bool(r['paired_rows']) for r in active) == 2
    assert '116 paired rows' in page.locator('#results').inner_text()
    page.locator('#results details summary').first.click()
    assert 'mixed groups or studies' in page.locator('#results').inner_text()
    layout()
    page.locator('#reset').click()
    if deep:
        with save('#export').open(encoding='utf-8-sig', newline='') as handle:
            selected = list(csv.DictReader(handle))
        assert [r['pmid'] for r in selected] == [r['pmid'] for r in active]
        with (ROOT/'catalog/shortlist.csv').open(encoding='utf-8',newline='') as fh:
            assert selected==[r for r in csv.DictReader(fh) if r['reading_order']]
    numbers = page.locator('.stats b').all_inner_texts()
    live = sum(r['active']=='yes' and r['outcome']=='include' for r in DATA['assessments'])
    assert numbers == [str(n) for n in (kinds['Challenge'], kinds['Vaccine'], live)]
    page.locator('[data-preset="vaccine"]').click()
    assert rows() == kinds['Vaccine'] and page.locator('#filter0').input_value() == 'Current list'
    page.locator('[data-preset="challenge"]').click()
    assert rows() == kinds['Challenge'] and page.locator('#filter1').input_value() == 'Challenge'
    page.locator('#filter0').select_option('Check linkage')
    assert rows() == tracks['Check linkage']
    layout()
    page.locator('#filter0').select_option('Check labels')
    assert rows() == tracks['Check labels'] and '—' in page.locator('#results tbody').inner_text()
    layout()
    page.locator('#reset').click()
    search('NCT01910519')
    assert rows() == 1 and 'P0101' in page.locator('#results').inner_text()
    page.locator('#results [data-open="P0101"]').click()
    assert page.locator('#detailBody .note').count() == 3
    assert 'GSE102012' in page.locator('#detailBody').inner_text()
    layout()
    page.keyboard.press('Escape')
    page.locator('#results details summary').click()
    assert 'Data and Code' in page.locator('#results').inner_text()
    assert page.locator('#results a[href*="NCT01910519"]').count() == 1
    page.locator('#reset').click()
    page.locator('#filter0').select_option('Reserve')
    assert rows() == tracks['Reserve'] == len(DATA['reading_list']) - len(active)
    layout()
    page.locator('#filter0').select_option('')
    assert rows() == len(DATA['reading_list'])
    page.locator('#reset').click()
    assert rows() == len(active)
    page.locator('#results [data-open="P0002"]').click()
    assert page.locator('#detail').is_visible()
    page.keyboard.press('Escape')
    page.locator('[data-preset="included"]').click()
    assert page.locator('#filter0').input_value() == 'Included' and rows() == 50
    included = [r for r in DATA['assessments'] if r['active'] == 'yes' and r['outcome'] == 'include']
    assert int(page.locator('#counter b').inner_text()) == len(included)
    first = page.locator('#results tbody tr').first.inner_text()
    page.locator('#later').click()
    assert '51–100' in page.locator('.paging').inner_text()
    assert page.locator('#results tbody tr').first.inner_text() != first
    if deep:
        with save('#export').open(encoding='utf-8-sig', newline='') as handle:
            entries = list(csv.DictReader(handle))
        assert [(r['database'], r['identifier']) for r in entries] == [
            (r['database'], r['identifier']) for r in included
        ]
    layout()
    page.locator('#earlier').click()
    assert page.locator('#results tbody tr').first.inner_text() == first
    page.locator('#filter5').select_option('Facts withheld')
    assert rows() == sum(r['extraction'] in ('withheld', 'inconsistent') for r in included)
    page.locator('#reset').click()
    assert int(page.locator('#counter b').inner_text()) == len(DATA['assessments'])
    page.locator('#filter11').select_option('suspended')
    assert rows() == sum(r['publication_check'] == 'suspended' for r in DATA['assessments'])
    assert 'Suspend reuse' in page.locator('#results').inner_text()
    assert '22685513' in page.locator('#results').inner_text()
    layout()
    page.locator('#reset').click()
    page.locator('#filter6').select_option('disputed inclusion')
    assert rows() == 2 and 'Disputed inclusion' in page.locator('#results').inner_text()
    assert 'Reported fields' not in page.locator('#results').inner_text()
    layout()
    page.locator('#reset').click()
    page.locator('#filter7').select_option('Retained fields')
    kept = [r for r in included if r['retained_fields'] == 'yes']
    assert int(page.locator('#counter b').inner_text()) == len(kept)
    if deep:
        with save('#export').open(encoding='utf-8-sig', newline='') as handle:
            exported = list(csv.DictReader(handle))
        assert [(r['database'], r['identifier']) for r in exported] == [
            (r['database'], r['identifier']) for r in kept
        ]
    page.locator('#filter8').select_option('Supported records')
    supported = [r for r in kept if r['confirmed_fields'] == 'yes']
    assert 0 < len(supported) < len(kept)
    assert int(page.locator('#counter b').inner_text()) == len(supported)
    assert 'Supported in the stricter check' in page.locator('#results').inner_text()
    if deep:
        with save('#export').open(encoding='utf-8-sig', newline='') as handle:
            downloaded = list(csv.DictReader(handle))
        with (ROOT / 'catalog/confirmed-records.csv').open(encoding='utf-8', newline='') as handle:
            archived = list(csv.DictReader(handle))
        assert [(r['database'], r['identifier']) for r in downloaded] == [
            (r['database'], r['identifier']) for r in archived
        ]
    page.locator('#filter9').select_option('different pathway')
    diffs = [r for r in supported if r['group_check'] == 'different pathway']
    assert int(page.locator('#counter b').inner_text()) == len(diffs)
    assert 'Later check · different pathway' in page.locator('#results').inner_text()
    page.locator('#filter9').select_option('same pathway')
    page.locator('#filter10').select_option('registration conflict')
    assert rows()==1 and 'Reported registration differs' in page.locator('#results').inner_text()
    layout()
    page.locator('#filter10').select_option('deposit coverage unverified')
    deposits = [r for r in supported if r['number_scope'] == 'deposit coverage unverified']
    assert int(page.locator('#counter b').inner_text()) == len(deposits)
    if deep:
        with save('#export').open(encoding='utf-8-sig', newline='') as handle:
            scoped = list(csv.DictReader(handle))
        assert len(scoped) == len(deposits)
        assert all(r['group_check'] == 'same pathway' and not (r['exposed'] or r['measured']) for r in scoped)
    page.locator('#filter10').select_option(index=0)
    page.locator('#filter9').select_option(index=0)
    page.locator('#filter8').select_option('Set aside after confirmation')
    assert int(page.locator('#counter b').inner_text()) == len(kept) - len(supported)
    assert 'Set aside after confirmation' in page.locator('#results').inner_text()
    assert 'Reported fields' not in page.locator('#results').inner_text()
    layout()
    page.locator('#reset').click()
    page.locator('#later').click()
    page.locator('#filter2').select_option('PubMed')
    assert '1–50' in page.locator('.paging').inner_text()
    search('36496417')
    assert rows() == 1 and 'P0102' in page.locator('#results').inner_text()
    page.locator('#results .evidence-trace summary').click()
    detail = page.locator('#results .evidence-trace').inner_text()
    assert 'AI-' in detail and 'undefined' not in detail and 'DOI' in detail
    search('231094')
    assert 'P0092 has two groups' in page.locator('#results').inner_text()
    assert 'Received 53' not in page.locator('#results').inner_text()
    page.locator('#results tbody tr').filter(has_text='PubMed 231094').first.locator('.evidence-trace summary').click()
    assert 'mixed study totals' in page.locator('#results').inner_text()
    search('31491384')
    record = page.locator('#results tbody tr').filter(has_text='PubMed 31491384').first
    record.locator('.evidence-trace summary').click()
    for deposit in ('GSE120717', 'GSE120718'):
        assert deposit in record.locator('.evidence-trace').inner_text()
    layout()
    tab('review')
    page.locator('#filter12').select_option('New evidence lead')
    assert rows()==2
    assert 'NCT05523089' in page.locator('#results').inner_text()
    assert '19870491' in page.locator('#results').inner_text()
    page.locator('#results details summary').filter(has_text='Later evidence').first.click()
    assert 'AI readings' in page.locator('#results').inner_text()
    layout()
    page.locator('#filter12').select_option('Still uncertain after rereading')
    assert int(page.locator('#counter b').inner_text()) == 16
    page.locator('#filter12').select_option(index=0)
    page.locator('#filter0').select_option('Unclear')
    assert int(page.locator('#counter b').inner_text()) == DATA['review_status']['stages']['unclear']
    tab('studies')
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
    tab('phases')
    phases = DATA['phase_review']
    supported = [r for r in phases if r['conservative']=='yes']
    assert int(page.locator('#counter b').inner_text()) == len(supported)
    page.locator('#results details summary').first.click()
    assert 'Publication ·' in page.locator('#results').inner_text()
    layout()
    if deep:
        with save('#export').open(encoding='utf-8-sig',newline='') as handle:
            download = list(csv.DictReader(handle))
        with (ROOT/'catalog/controlled-records.csv').open(encoding='utf-8',newline='') as handle:
            assert download==list(csv.DictReader(handle))
    page.locator('[data-preset="explicit"]').click()
    assert page.locator('#filter10').input_value()=='Explicit follow-up'
    assert int(page.locator('#counter b').inner_text()) == 24
    assert 'Later reading' in page.locator('#results').inner_text()
    if deep:
        with save('#export').open(encoding='utf-8-sig',newline='') as handle:
            explicit_rows = list(csv.DictReader(handle))
        with (ROOT/'catalog/explicit-repeats.csv').open(encoding='utf-8',newline='') as handle:
            assert [r['case_id'] for r in explicit_rows]==[r['case_id'] for r in csv.DictReader(handle)]
    page.locator('#filter12').select_option('Both support repetition')
    assert int(page.locator('#counter b').inner_text()) == 19
    page.locator('#filter12').select_option(index=0)
    page.locator('#filter8').select_option('Retained after multi-ID check')
    assert int(page.locator('#counter b').inner_text()) == 23
    page.locator('#filter9').select_option('Count available')
    assert int(page.locator('#counter b').inner_text()) == 6
    page.locator('#filter12').select_option('Both support repetition')
    assert int(page.locator('#counter b').inner_text()) == 4
    layout()
    page.locator('#reset').click()
    page.locator('#filter8').select_option('Retained after multi-ID check')
    assert int(page.locator('#counter b').inner_text()) == 51
    page.locator('#reset').click()
    page.locator('#filter9').select_option('Count available')
    assert int(page.locator('#counter b').inner_text()) == 11
    page.locator('#reset').click()
    page.locator('[data-preset="priorLinks"]').click()
    assert int(page.locator('#counter b').inner_text()) == sum(r['study_link']=='catalog link' for r in supported)
    page.locator('[data-preset="allPhases"]').click()
    assert int(page.locator('#counter b').inner_text()) == len(phases)
    search('35759279')
    assert rows() == 1 and 'Main record set aside' in page.locator('#results').inner_text()
    page.locator('#results details summary').first.click()
    assert 'registration conflict' in page.locator('#results').inner_text()
    layout()
    page.locator('#reset').click()
    assert int(page.locator('#counter b').inner_text()) == len(supported)
    tab('additional')
    newly = DATA['additional_publications']
    comparisons = DATA['additional_comparison']
    assert rows() == 50 and page.locator('#filter0').input_value() == 'Additional reports'
    assert int(page.locator('#counter b').inner_text()) == len(newly)
    assert len({r['polis_id'] for r in newly}) == len(newly)
    reference = newly[0]
    if deep:
        with save('#export').open(encoding='utf-8-sig', newline='') as handle:
            selected = list(csv.DictReader(handle))
        with (ROOT / 'catalog/additional-inclusions.csv').open(encoding='utf-8', newline='') as handle:
            assert selected == list(csv.DictReader(handle))
    page.locator('#later').click()
    assert newly[50]['polis_id'] in page.locator('#results tbody tr').first.inner_text()
    search(reference['file_id'])
    assert rows() == 1
    page.locator(f'#results [data-open="{reference["polis_id"]}"]').first.click()
    assert reference['file_id'] in page.locator('#detailBody').inner_text()
    assert page.locator('#detailBody a').first.get_attribute('href') == reference['url']
    assert 'provisional ID' in page.locator('#detailBody').inner_text()
    layout()
    page.keyboard.press('Escape')
    page.locator('#reset').click()
    for pid,label in [('P1052','Later review · Outside scope'),('P0780','Later review · Controlled infection')]:
        search(pid)
        page.locator(f'#results [data-open="{pid}"]').first.click()
        assert label in page.locator('#detailBody').inner_text()
        page.keyboard.press('Escape')
        page.locator('#reset').click()
    page.locator('#filter4').select_option('check correction')
    assert int(page.locator('#counter b').inner_text()) == sum(
        r['publication_status']=='check correction' for r in newly
    )
    page.locator('[data-preset="recheck"]').click()
    assert rows() == sum(r['decision']=='eligible' and r['main_status']!='include' for r in comparisons) == 4
    assert 'E0009' in page.locator('#results').inner_text()
    page.locator('#results details summary').filter(has_text='Readings').first.click()
    assert 'First ·' in page.locator('#results').inner_text()
    layout()
    page.locator('[data-preset="compared"]').click()
    assert int(page.locator('#counter b').inner_text()) == len(comparisons)
    assert '119 comparable decisions and 30 unavailable' in page.locator('body').inner_text()
    if deep:
        with save('#export').open(encoding='utf-8-sig', newline='') as handle:
            selected = list(csv.DictReader(handle))
        with (ROOT / 'catalog/additional-comparison.csv').open(encoding='utf-8', newline='') as handle:
            assert selected == list(csv.DictReader(handle))
        page.goto(CATALOG+'#'+reference['polis_id'])
        assert page.locator('#drawerid').inner_text().startswith(reference['polis_id'])
        page.keyboard.press('Escape')
    tab('files')
    inventory = DATA['host_inventory']
    combined = DATA['host_collection']
    assert f"{combined['samples']:,} sample rows from {combined['series']} series" in page.locator('body').inner_text()
    assert page.locator('a[href="../docs/host-collection.md"]').first.is_visible()
    assert page.locator('a[href="host-collection.csv"]').first.is_visible()
    def totals():
        return page.locator('#file-totals strong').all_inner_texts()
    assert rows() == len(inventory)
    assert totals() == ['4,275','417','1,266','19']
    assert page.locator('#results .inner').filter(has_text='undefined').count()==0
    if deep:
        with save('#export').open(encoding='utf-8-sig', newline='') as handle:
            result=list(csv.DictReader(handle))
        with (ROOT/'catalog/host-inventory.csv').open(encoding='utf-8',newline='') as handle:
            assert result==list(csv.DictReader(handle))
    page.locator('#filter1').select_option('Paired support')
    assert rows()==2 and totals()==['420','417','0','0']
    page.locator('#filter2').select_option('Controlled infection')
    assert rows()==1 and totals()==['119','116','0','0']
    assert 'E-MTAB-13038' in page.locator('#results').inner_text()
    page.locator('#results [data-open="P0012"]').first.click()
    assert page.locator('#detail').is_visible()
    page.keyboard.press('Escape')
    page.locator('[data-preset="extraFile"]').click()
    assert rows()==6 and totals()==['0','0','1,266','0']
    search('P0201')
    assert rows()==1
    page.locator('#results summary').filter(has_text='Source links').click()
    assert '30374129' in page.locator('#results').inner_text()
    assert 'unresolved inclusion' in page.locator('#results').inner_text()
    layout()
    page.locator('[data-preset="noFile"]').click()
    assert rows()==19 and totals()==['0','0','0','19']
    search('FR-FCM-Z2NZ')
    assert rows()==1 and 'unconfirmed' in page.locator('#results').inner_text()
    search('GSE274606')
    page.locator('#results summary').filter(has_text='Source links').click()
    assert 'matching title' in page.locator('#results').inner_text()
    page.locator('#reset').click()
    assert rows()==len(inventory)
    page.locator('[data-preset="firstFile"]').click()
    assert rows()==13
    if width>900:
        page.locator('#results [data-sort="1"]').click()
        page.locator('#results [data-sort="1"]').click()
        assert page.locator('#sort-order').input_value()=='1:-1'
    else:
        page.get_by_role('combobox',name='Sort results',exact=True).select_option('1:-1')
    assert 'GSE73072' in page.locator('#results tbody tr').first.inner_text()
    if deep:
        with save('#export').open(encoding='utf-8-sig',newline='') as handle:
            result=list(csv.DictReader(handle))
        assert len(result)==13 and result[0]['accession']=='GSE73072'
        assert sum(int(r['retained']) for r in result)==4275
    layout()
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
    tab('appraisals')
    assert rows() == len(DATA['appraisals']) == 71
    page.locator('#filter4').select_option('conflicting')
    assert rows() == 4
    search('GSE253685')
    assert rows() == 1
    page.locator('#results summary').click()
    assert page.locator('#results .trace').count() == 6
    assert 'Adjudicated after' in page.locator('#results').inner_text()
    layout()
    if deep:
        with save('#export').open(encoding='utf-8-sig', newline='') as handle:
            exported = list(csv.DictReader(handle))
        assert len(exported) == 1 and exported[0]['reporting_consistency'] == 'conflicting'
    page.locator('#results button[data-open="P0016"]').click()
    assert 'Conflicting evidence' in page.locator('#detailBody').inner_text()
    page.locator('#detailBody summary', has_text='Record evidence').click()
    assert 'conflicting identity' in page.locator('#detailBody').inner_text()
    layout()
    page.keyboard.press('Escape')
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
    search('Alfred Hero 26801061')
    source = page.locator('#results tr').filter(has_text='PMID26801061').first
    source.locator('summary').filter(has_text='Liu et al. (2016)').click()
    assert 'Tzu-Yu Liu, Thomas Burke' in source.inner_text() and 'Alfred O Hero' in source.inner_text()
    if deep:
        with save('#export').open(encoding='utf-8-sig', newline='') as handle:
            papers = {r['source_id']: r for r in csv.DictReader(handle)}
        assert papers['PMID26801061']['authors'].split('|')[-1] == 'Alfred O Hero'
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
        assert exported[0]['check'] == 'supported initially' and exported[0]['check_source']
    page.locator('#reset').click()
    search('C026')
    assert 'Provisional count' in page.locator('#results').inner_text()
    assert '39855249' in page.locator('#results').inner_text()
    if deep:
        with save('#export').open(encoding='utf-8-sig', newline='') as handle:
            exported = list(csv.DictReader(handle))
        assert {r['notice_effect'] for r in exported} == {'unresolved'}
        assert {r['notice_pmid'] for r in exported} == {'39855249'}
    layout()
    page.locator('#reset').click()
    page.locator('#filter5').select_option('unresolved')
    assert rows() == 1 and 'C041' in page.locator('#results').inner_text()
    assert 'Disputed' in page.locator('#results').inner_text()
    layout()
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
    trace = DATA['citation_search']
    for i, m in enumerate([trace['fresh'], *trace['pathways'], *trace['eras'], *trace['checks']]):
        page.locator('#traceGroup').select_option(str(i))
        score = page.locator('#traceScore').inner_text()
        if m['denominator']:
            for key in ('original','expanded'):
                assert f'{m[key]}/{m["denominator"]}' in score
        else:
            assert 'Untested' in score and 'NaN' not in score
    page.locator('#traceGroup').select_option('0')
    page.locator('#traceReview summary').click()
    for value, count in [('all',65),('action',27),('unclear',22),('unavailable',2),
                         ('absent',3),('missed',0),('added',3)]:
        page.locator('#traceFilter').select_option(value)
        assert page.locator('#traceList li').count() == count
        assert page.locator('#saveTrace').is_disabled() == (count == 0)
    layout()
    if deep:
        with save('#saveTrace').open(encoding='utf-8-sig', newline='') as f:
            added = list(csv.DictReader(f))
        with (ROOT / 'catalog/citation-added.csv').open(encoding='utf-8',newline='') as f:
            assert added == list(csv.DictReader(f))
    expanded = DATA['expanded_search']
    for i, result in enumerate([expanded['fresh'], *expanded['pathways'], *expanded['eras']]):
        page.locator('#benchmarkGroup').select_option(str(i))
        score = page.locator('#benchmarkScore').inner_text()
        for method in ('original', 'expanded'):
            assert f'{result[method]}/{result["denominator"]}' in score
        assert result['result'] in score
    page.locator('#benchmarkReview summary').click()
    for status, total in (('negative', 1), ('unavailable', 2), ('unclear', 31), ('all', 46), ('miss', 12)):
        page.locator('#benchmarkFilter').select_option(status)
        assert page.locator('#benchmarkList li').count() == total
    layout()
    files = page.locator('#results a[href^="../"]').evaluate_all(
        'els => els.map(el => el.getAttribute("href"))'
    )
    assert {'../docs/protocol.md', '../data/review/README.md', '../docs/vaccination.md'} <= set(files)
    assert all((ROOT / 'catalog' / name).is_file() for name in files)
    assert f'{DATA["review_status"]["stages"]["screening_excluded"]:,} records' in page.locator('#results').inner_text()
    if deep:
        with save('#saveActiveQueries').open(encoding='utf-8-sig', newline='') as handle:
            queries = list(csv.DictReader(handle))
        assert queries == [{**r, 'hits': str(r['hits'])} for r in expanded['queries']]
        with save('#saveBenchmark').open(encoding='utf-8-sig', newline='') as handle:
            missed = list(csv.DictReader(handle))
        with (ROOT / 'catalog/benchmark-misses.csv').open(encoding='utf-8', newline='') as handle:
            assert missed == list(csv.DictReader(handle))
        with save('#savePopulations').open(encoding='utf-8-sig', newline='') as handle:
            assert list(csv.DictReader(handle)) == DATA['populations']
        assert json.loads(save('#saveJSON').read_text(encoding='utf-8')) == DATA
        with save('#saveQueries').open(encoding='utf-8-sig', newline='') as handle:
            queries = list(csv.DictReader(handle))
        assert queries == [{**r, 'hits': str(r['hits'])} for r in DATA['queries']]
        page.locator('#results [data-tab="archive"]').click()
        assert rows() == len(DATA['repository_screen'])
    page.goto(CATALOG + '#P0103')
    page.locator('#detail[open]').wait_for()
    assert page.locator('#drawerid').inner_text().startswith('P0103')
    assert page.locator('#detailBody .note').count() == 1
    layout()
    page.locator('#close').click()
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


def verify_figure_spacing(page, filename):
    """Check neighboring labels and counts, allowing a one-pixel baseline offset."""
    page.goto((ROOT / 'catalog' / filename).as_uri())
    collisions = page.evaluate("""() => {
        const all = [...document.querySelectorAll('text')];
        const labels = all.map(el => ({
            label: el.textContent, line: el.getAttribute('y'), box: el.getBBox()
        }));
        return labels.slice(1).flatMap((b, i) => {
            const a = labels[i];
            const gap = b.box.x - a.box.x - a.box.width;
            return Math.abs(a.line - b.line) <= 1 && gap < 3 ? [[a.label, b.label, gap]] : [];
        });
    }""")
    assert not collisions, collisions


def verify_rna_quality(page, width):
    """Exercise the script-free release summary at every supported width."""
    page.goto((ROOT / 'catalog/rna-quality.html').as_uri())
    with (ROOT / 'catalog/rna-series.csv').open(encoding='utf-8', newline='') as handle:
        series = list(csv.DictReader(handle))
    assert page.locator('dl dd').all_inner_texts() == ['19', '16', '8', '3,168']
    assert page.locator('details.series').count() == len(series) == 19
    assert page.locator('.block .track').count() == 8
    page.locator('.more > details').first.locator(':scope > summary').click()
    for r in series:
        box = page.locator('#' + r['accession'])
        summary = box.locator('summary')
        assert summary.is_visible()
        if int(r['priority_units']):
            assert summary.locator('.number').inner_text() == r['screened'] + '/' + r['trajectories']
            ratio = box.locator('.track').evaluate('(el) => el.firstElementChild.getBoundingClientRect().width / el.getBoundingClientRect().width')
            assert abs(ratio - int(r['screened']) / int(r['trajectories'])) < .003
        summary.focus()
        summary.press('Enter')
        assert box.locator('a').get_attribute('href') == r['url']
        assert r['caution'] in box.inner_text()
        assert box.locator('.row2').count() == int(r['units'])
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), (r['accession'], width)
        summary.press('Enter')
    criteria = page.locator('.more > details').last
    criteria.locator('summary').click()
    assert 'seven series' in criteria.inner_text() or '7 at 95%' in criteria.inner_text()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--channel', default='chrome', help='Chrome by default. Use chromium or headless-shell for bundled browsers.'
    )
    parser.add_argument(
        '--sentinels-only', action='store_true', help='Check text handling and export only'
    )
    args = parser.parse_args()
    with sync_playwright() as p:
        channel = None if args.channel == 'headless-shell' else args.channel
        browser = p.chromium.launch(channel=channel, headless=True)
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
                if w in (1390, 320):
                    verify_reader(page)
                if w == 1390:
                    verify_figure_spacing(page, 'figure-1.svg')
                    verify_figure_spacing(page, 'selection-flow.svg')
                verify(page, w, deep=w == 1390)
                verify_citation_queue(page, w)
                verify_controlled_review(page, w)
                verify_outcomes(page, w)
                verify_linkage(page, w)
                verify_rna_quality(page, w)
            assert not issues, issues
            print(f'Passed offline browser checks at {w} × {h}.', flush=True)
            context.close()
            if args.sentinels_only:
                break
        browser.close()


if __name__ == '__main__':
    main()
