#!/usr/bin/env python3
"""Replay targeted follow-up on the unresolved main records and keep earlier decisions intact."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

import availability_sources as sources
import availability_replay
from benchmark import rows
from catalog import ROOT, indexed, require
from materials import private
import confirmation
from reference_review import read_time
from reference_sources import digest
import registry_audit as registry
import review_results
from render import GENERATED, table
from screening import record_key, as_csv

BASE = sources.BASE
PLANS = {
    'initial': ('availability.md', 'ca682c09f6f824d01ffac198b49f459a38c721f1', ('Y1', 'Y2', 'Y3')),
    'additional': ('additional-abstracts.md', 'd212e22f668d592476ada250baf8a1a083aeabde', ('Y4', 'Y5', 'Y6')),
}
FILES = (
    'case_id',
    'database',
    'identifier',
    'prior_sha256',
    'kind',
    'source_url',
    'new_sha256',
    'retrieved_utc',
    'units',
    'lines',
    'sha256',
)
LOCATIONS = ('case_id', 'line', 'origin', 'pointer', 'section')
QUESTIONS = confirmation.QUESTIONS
VOTES = (
    'case_id',
    'reviewer',
    'position',
    'sha256',
    'submitted_utc',
    *QUESTIONS,
    *(f + '_lines' for f in QUESTIONS),
)
ARCHIVES = ('responses.csv', 'discovery.csv', 'matches.csv')
PRIMARY = 'initial'
SECOND = 'additional'


def submitted_guide():
    def instructions(path):
        return (ROOT / 'docs' / path).read_text(encoding='utf-8').split('## Instructions to the readers\n')[
            1
        ].split('\n## Adjudication')[0].strip() + '\n'

    return instructions('availability.md') + '\n' + instructions('confirmation.md')


def order(keys, seat):
    return sorted(keys, key=lambda key: digest(['POLIS-followup-1', seat, key]))


def order_digest(keys, seat):
    return sha256(''.join(k + '.txt\n' for k in order(keys, seat)).encode()).hexdigest()


def verify_plan(batch, lock, folder):
    path, commit, seats = PLANS[batch]
    require(
        lock['plan_commit'] == commit
        and lock['plan_sha256'] == sources.sha(ROOT / 'docs' / path)
        and lock['guide_sha256'] == sha256(submitted_guide().encode()).hexdigest()
        and lock['confirmed_sha256'] == sources.sha(ROOT / 'docs/confirmation.md')
        and set(lock['orders']) == set(seats),
        'Changed source review plan or readers',
    )
    for key in ('files', 'lines', 'readings'):
        require(lock[key + '_sha256'] == sources.sha(folder / (key + '.csv')), 'Changed availability ' + key)
    times = tuple(read_time(lock[k]) for k in ('assigned_utc', 'adjudication_utc', 'frozen_utc'))
    require(times[0] <= times[1] <= times[2], 'Changed availability chronology')
    return times


def verify_locations(lines, files, registry_rows, original):
    grouped = defaultdict(dict)
    for r in lines:
        key, number, pointer, section = r['case_id'], r['line'], r['pointer'], r['section']
        require(key in files and number == str(len(grouped[key]) + 1), 'Missing, duplicate or unordered line')
        f = files[key]
        k = record_key(f)
        if r['origin'] == 'original':
            ok = (
                (section == 'Title' and pointer == 'title')
                or (
                    section == 'Registration'
                    and k[0] == 'ClinicalTrials.gov'
                    and re.fullmatch('header-[1-9][0-9]*', pointer)
                )
                or (
                    section == 'Earlier summary'
                    and re.fullmatch('P[1-9][0-9]*', pointer)
                    and int(pointer[1:]) <= int(original[k]['passages'])
                )
            )
        elif r['origin'] == 'later':
            if f['kind'] == 'Posted results':
                ok = (section == 'Result count' and pointer == 'table') or (
                    section in ('Result timeframe', 'Outcome title', 'Outcome definition')
                    and pointer in registry_rows[k[1]]['measured_positions'].split('|')
                )
            elif f['kind'] == 'Public PDF':
                ok = (
                    section == 'Page'
                    and re.fullmatch('[1-9][0-9]*', pointer)
                    and int(pointer) <= int(f['units'])
                )
            else:
                ok = section in ('Abstract', 'Unavailable passage') and pointer == '1'
        else:
            ok = False
        require(ok, 'Unexpected evidence origin or locator')
        grouped[key][number] = r
    for key, r in files.items():
        require(
            len(grouped[key]) == int(r['lines'])
            and any(v['origin'] == 'later' for v in grouped[key].values()),
            'Missing follow-up material',
        )
    return grouped


def verify_files(files, batch, original, discovery, calls, registry_rows):
    additional = {('PubMed', r['identifier']): r for r in discovery if r['batch'] == batch}
    clinical = (
        {
            ('ClinicalTrials.gov', r['identifier']): r
            for r in registry_rows.values()
            if r['decision'] == 'unclear' and int(r['with_measurements']) > 0
        }
        if batch == PRIMARY
        else {}
    )
    expected = sorted([*additional, *clinical])
    offset = 1 if batch == PRIMARY else 15
    require(
        list(files) == [f'Y{i:04d}' for i in range(offset, offset + len(expected))]
        and [record_key(f) for f in files.values()] == expected
        and (batch != PRIMARY or len(files) == 14),
        'Targeted reader assignments do not match the searches',
    )
    for f in files.values():
        key = record_key(f)
        require(
            f['prior_sha256'] == original[key]['sha256']
            and re.fullmatch('[0-9a-f]{64}', f['sha256'])
            and all(re.fullmatch('[1-9][0-9]*', f[field]) for field in ('lines', 'units')),
            'Invalid follow-up file record',
        )
        if key in clinical:
            rr = clinical[key]
            expected_source = (rr['sha256'], rr['retrieved_utc'], rr['url'], 'Posted results', rr['outcomes'])
        else:
            item = additional[key]
            src = calls[item['document']]
            url = (
                sources.crossref(item['previous_doi'])
                if batch == PRIMARY
                else 'https://doi.org/' + item['alternative_doi']
            )
            n = '1'
            if item['public_version']:
                url = sources.CLOUD + item['public_version'] + '/' + item['document']
                n = {'PMC12247904.1': '47', 'PMC2133353.1': '18', 'PMC2138417.1': '13'}[
                    item['public_version']
                ]
            expected_source = (src['sha256'], src['retrieved_utc'], url, item['material'], n)
        require(
            tuple(f[x] for x in ('new_sha256', 'retrieved_utc', 'source_url', 'kind', 'units'))
            == expected_source,
            'Different follow-up source, time or page count',
        )


def reconcile(batch, files, locations, votes, lock, times):
    first, second, third = PLANS[batch][2]
    initial = {s: {k: str(i) for i, k in enumerate(order(files, s), 1)} for s in (first, second)}
    grouped = defaultdict(dict)
    for vote in votes:
        key = vote['case_id']
        seat = vote['reviewer'].removeprefix('AI-')
        require(
            key in files
            and seat in (first, second, third)
            and vote['reviewer'] == 'AI-' + seat
            and seat not in grouped[key],
            'Unknown assignment or duplicate vote',
        )
        grouped[key][seat] = vote
    disputes = []
    results = []

    def check(v, fields, lo, hi):
        stamp = confirmation.validate_vote(v, files[key], fields, lo)
        require(stamp <= hi, 'Late follow-up decision')
        for q in fields:
            cites = [locations[key][p] for p in v[q + '_lines'].split('|')]
            if q == 'repeat' and v[q] == 'Y':
                require(
                    any(
                        c['origin'] == 'later'
                        and c['section'] in ('Page', 'Abstract', 'Outcome title', 'Outcome definition')
                        for c in cites
                    ),
                    'Affirmative repetition needs substantive later evidence',
                )
            if v[q] != 'U':
                require(
                    any(c['section'] != 'Unavailable passage' for c in cites),
                    'A missing passage can only support uncertainty',
                )
            if (q == 'repeat' and v[q] == 'Y') or (q == 'exposure' and v[q] in ('I', 'B', 'V')):
                require(
                    any(
                        c['section']
                        not in ('Title', 'Result count', 'Result timeframe', 'Unavailable passage')
                        for c in cites
                    ),
                    'Title, count or schedule alone cannot establish eligibility',
                )

    for key in files:
        require(read_time(files[key]['retrieved_utc']) <= times[0], 'File postdates assignment')
        pair = grouped[key]
        for s in initial:
            require(s in pair and pair[s]['position'] == initial[s][key], 'Incomplete pair or wrong position')
            check(pair[s], QUESTIONS, times[0], times[1])
        delta = [q for q in QUESTIONS if pair[first][q] != pair[second][q]]
        require(bool(delta) == (third in pair), 'Adjudication coverage changed')
        if delta:
            disputes.append(key)
            check(pair[third], delta, times[1], times[2])

        def code(seat):
            return ''.join(pair[seat][q] or '-' for q in QUESTIONS) if seat in pair else ''

        result = ''.join(pair[third if q in delta else first][q] for q in QUESTIONS)
        positive = result in ('IYD', 'BYD', 'VYD')
        results.append(
            dict(
                case_id=key,
                first=code(first),
                second=code(second),
                differences=delta,
                adjudication=code(third),
                result=result,
                supported='yes' if positive else 'no',
            )
        )
    require(
        all(grouped[k][third]['position'] == str(i) for i, k in enumerate(order(disputes, third), 1))
        and all(
            lock['orders'][s] == order_digest(disputes if s == third else files, s)
            for s in (first, second, third)
        ),
        'Invalid follow-up order',
    )
    return results


def all_batches(d, discovery, calls, folder=BASE):
    earlier = {record_key(r): r for r in rows(review_results.FOLDER / 'files.csv', review_results.FILE)}
    trials = indexed(registry.reconcile(d, rows(registry.BASE / 'index.csv', registry.INDEX)), 'identifier')
    by_id = {
        r['identifier']: r for r in d['assessments'] if r['database'] in ('PubMed', 'ClinicalTrials.gov')
    }
    cases = []
    last = None
    for batch in PLANS:
        path = folder / batch
        lock = json.loads((path / 'freeze.json').read_bytes())
        times = verify_plan(batch, lock, path)
        require(not last or last <= times[0], 'Additional assignments predate initial readings')
        last = times[-1]
        files = indexed(rows(path / 'files.csv', FILES), 'case_id')
        verify_files(files, batch, earlier, discovery, calls, trials)
        locations = verify_locations(rows(path / 'lines.csv', LOCATIONS), files, trials, earlier)
        results = reconcile(batch, files, locations, rows(path / 'readings.csv', VOTES), lock, times)
        for result in results:
            f = files[result['case_id']]
            old = by_id[f['identifier']]
            cases.append(
                dict(
                    batch=batch,
                    **result,
                    database=old['database'],
                    identifier=old['identifier'],
                    url=old['url'],
                    study_ids=old['study_ids'],
                    original=old['outcome'],
                    original_current=old['active'],
                    current_lead='yes'
                    if (
                        result['supported'] == 'yes'
                        and old['active'] == 'yes'
                        and not old['notice_pmids']
                        and old['publication_check'] in ('no listed flag', 'outside PubMed check')
                    )
                    else 'no',
                    initial_material=old['level'],
                    later_material=f['kind'],
                    later_source=f['source_url'],
                    publication_check=old['publication_check'],
                    notices=old['notice_pmids'],
                )
            )
    return cases, trials


def load_review(d, folder=BASE, raw=None):
    lock = json.loads((folder / 'manifest.json').read_bytes())
    names = [*ARCHIVES, *[s + '/freeze.json' for s in PLANS]]
    require(lock == {x: sources.sha(folder / x) for x in names}, 'Changed alternate source register')
    calls = sources.requests(folder)
    discovery = rows(folder / 'discovery.csv', sources.DISCOVERY)
    matches = rows(folder / 'matches.csv', sources.MATCH)
    sources.lookup(d, calls, published=(discovery, matches))
    if raw:
        require(sources.lookup(d, calls, raw) == (discovery, matches), 'Different alternate source replay')
    cases, trials = all_batches(d, discovery, calls, folder)
    return discovery, matches, cases, trials


def worklist(d, queue, discovery, matches, cases, trials):
    """Keep public lookup information apart from the original decision and the live screening state."""
    frame = sources.selection(d)
    current = {record_key(r): r for r in queue}
    lookup = {record_key(r): r for r in discovery}
    assessed = {record_key(r): r for r in cases}
    compare = {record_key(r): r for r in d['additional_comparison']}
    groups = defaultdict(list)
    for item in matches:
        if sources.scores(item) >= 4:
            groups[item['pmid']].append(item)
    known = sources.known_dois()
    result = []
    for key, r in sorted(frame.items()):
        db, identifier = key
        citation = lookup.get(key, {})
        trial = trials.get(identifier, {}) if db == 'ClinicalTrials.gov' else {}
        follow = assessed.get(key, {})
        original = compare.get(key, {})
        best = citation.get('alternative_doi', '')
        partial = [m['doi'] for m in groups.get(identifier, []) if m['doi'] != best] if db == 'PubMed' else []
        parent = citation.get('parent_doi', '')
        next_step = (
            'Check changed decision'
            if r['active'] != 'yes'
            else 'Check linked version or notice'
            if r['notice_pmids']
            or r['publication_check'] in ('suspended', 'notice', 'check correction', 'check version')
            else 'Reconcile new support with earlier decision and overlap'
            if follow.get('supported') == 'yes'
            else 'Compare separate abstract and original evidence'
            if original.get('decision') == 'eligible'
            else 'Check candidate citation against the publisher'
            if partial
            else 'Check parent publication'
            if parent
            else 'Check remaining uncertainties after rereading'
            if follow
            else 'Check for observed results or linked publications'
            if trial
            else 'Check source population against cited reports'
            if r['cites_publications']
            else 'Check full report, version and population'
            if db in ('PubMed', 'PubMed Central', 'DOI')
            else 'Check source evidence for assignment and repeated observations'
        )
        result.append(
            dict(
                database=db,
                identifier=identifier,
                url=r['url'],
                study_ids=r['study_ids'],
                original_status=r['outcome'],
                original_level=r['level'],
                original_current=r['active'],
                current_stage=current[key]['stage'],
                current_status=current[key]['status'],
                earlier_doi=r['doi'],
                pmcid=r['pmcid'],
                index_source=citation.get('index_source', ''),
                index_id=citation.get('index_id', ''),
                public_version=citation.get('public_version', ''),
                alias=citation.get('doi_alias', ''),
                matched_doi=best,
                other_candidate_dois=partial,
                component_of=parent,
                parent_pmids=sorted(known.get(parent, [])),
                publication_check=r['publication_check'],
                notices=r['notice_pmids'],
                linked_registrations=r['linked_registrations'],
                cites_publications=r['cites_publications'],
                cited_by_sources=r['cited_by_sources'],
                trial_results=trial.get('finding', ''),
                numeric_outcomes=trial.get('with_measurements', ''),
                earlier_comparison=original.get('file_id', ''),
                comparison_decision=original.get('decision', ''),
                batch=follow.get('batch', ''),
                case_id=follow.get('case_id', ''),
                result=follow.get('result', ''),
                later_support=follow.get('supported', ''),
                current_lead=follow.get('current_lead', ''),
                next_check=next_step,
            )
        )
    return result


def report(work, cases, matches, repeat):
    base = '../data/review/history/2026-12-26.27/availability'
    counts = Counter(r['original_status'] for r in work)
    studies = Counter(r['database'] for r in work)
    links = {record_key(r): r for r in work}

    def details(group):
        return [r for r in cases if r['batch'] == group]

    def profile(name, subset):
        return [
            name,
            len(subset),
            sum(not r['differences'] for r in subset),
            *(sum(q in r['differences'] for r in subset) for q in QUESTIONS),
            sum(r['supported'] == 'yes' for r in subset),
        ]

    additions = [r for r in cases if r['supported'] == 'yes']
    exact = [r for r in work if r['matched_doi']]
    near = [r for r in work if r['other_candidate_dois']]
    trials = Counter(r['trial_results'] for r in work if r['trial_results'])
    return (
        '\n\n'.join(
            [
                GENERATED + '# What became available for the unresolved records?',
                '[All earlier uncertainties](unresolved-evidence.csv) · [Follow-up decisions](later-readings.csv) · [Original assessments](assessments.csv) · [How the files were chosen](../docs/availability.md)',
                f'The original review marked **{len(work)} records unresolved** ({counts["unclear"]} unclear and '
                f'{counts["unavailable"]} with insufficient evidence). Later AI reviewers considered additional material for **{len(cases)}**. '
                f'Of those, **{len(additions)}** supported an assigned exposure, repeated host observations and a direct contribution. '
                f'{sum(r["current_lead"] == "yes" for r in cases)} remain leads with an unchanged main decision and no listed notice requiring a check. '
                'The follow-up replaced no earlier decision or count. The files were selected for available evidence, so the proportion cannot be extrapolated.',
                f'{sum(r["original_current"] == "yes" for r in work)} of the original decisions are still current. '
                'Check the [live status](screening.csv) before using the worklist. Other records can be reopened separately.',
                '## What the follow-up found in the December edition',
                'These observations use the [original links](https://github.com/nickbrazeau/POLIS/blob/3379cbc6143799b66b4db1512b138d34115fe154/catalog/assessments.csv) in the December assessment. The table below flags whether each positive case is still a lead.',
                'The readers supported [NCT05523089](https://clinicaltrials.gov/study/NCT05523089) (Y0009) after examining selected results fields. '
                'The [registration link](../data/review/registrations.csv) and [existing report](https://pubmed.ncbi.nlm.nih.gov/41060047/) both point to [P0041](evidence.md#P0041). '
                'The paper is H0002 in the [earlier assessment](phase-review.csv). The registration does not establish a second trial.',
                'They also supported [PMID 19870491](https://pubmed.ncbi.nlm.nih.gov/19870491/) (Y0011), a 1936 article, after selected PDF passages became available. '
                'The archived edition had no established study link for this paper. Both leads concerned controlled infection. '
                'The follow-up did not perform all the [conservative checks](phase-review.md), including the population and registration comparisons. '
                'It did not add either record to the [selection with explicit within-person evidence](repeat-evidence.md).',
                '## Sources checked',
                f'- **{studies["PubMed"]} PubMed records.** Europe PMC returned 248 MED records by PMID. The other three matched preprints by DOI. '
                'Of 68 with PMC identifiers, 13 had article excerpts in the original review. For the other 55, the [PMC Cloud Service](https://pmc.ncbi.nlm.nih.gov/tools/cloud/) listed three public document versions. Their XML lacked article-body paragraphs. Reviewers received selected material from the PDFs. A missing cloud listing cannot establish that a paper is inaccessible elsewhere.\n'
                '- **105 titles without abstracts in the original PubMed material.** For 52 with DOIs, Crossref provided two abstracts. Five other records had DOIs in Europe PMC and supplied three abstracts after matching. The 48 remaining title searches identified one additional abstract under all six matching criteria. '
                'The four later cases formed a separate group. For Y0015 the selection retained no usable passage, so the reviewers saw only the availability note.\n'
                f'- **{studies["ClinicalTrials.gov"]} registrations.** The [results audit](trial-results.csv) found {trials["no results posted"]} with no results posted, '
                f'{trials["no measurement values"]} with results but no measurement values and {trials["numeric result"]} with numeric results. Only the last group was assigned. Presence of numbers alone could not establish repetition.\n'
                f'- **{studies["DOI"]} records identified by DOI alone.** Three matched Crossref and one matched DataCite. One [component](https://doi.org/10.1371/journal.pone.0342676.s011) refers to an [already indexed publication](https://pubmed.ncbi.nlm.nih.gov/41666202/). The relationship does not supply the missing observations.\n'
                f'- **{len(work) - sum(studies[k] for k in ("PubMed", "ClinicalTrials.gov", "DOI"))} other records.** The worklist retains their earlier decisions, links and outstanding checks. They were outside the new searches.',
                '## Which records were reread?',
                'Two AI readers worked separately in each batch. A third considered only differences. Read the codes from left to right as assignment, repeated observation and direct contribution. '
                'I, B and V represent qualifying controlled infection, sequential exposure and assigned vaccination. Y means observed host repetition and D direct evidence. '
                'U indicates uncertainty. A dash in the adjudication column preserves an agreed field. See the [full codebook](../docs/confirmation.md#instructions-to-the-readers).',
                table(
                    [
                        'Batch',
                        'Files',
                        'Both agreed on all fields',
                        'Assignment differed',
                        'Repeat differed',
                        'Contribution differed',
                        'All supported',
                    ],
                    [
                        profile('Initial', details(PRIMARY)),
                        profile('Additional abstracts', details(SECOND)),
                        profile('Total', cases),
                    ],
                ),
                table(
                    [
                        'File',
                        'Source',
                        'Initial material',
                        'New material',
                        'First',
                        'Second',
                        'Adjudication',
                        'Settled',
                        'Later support',
                        'Current lead',
                    ],
                    [
                        [
                            r['case_id'],
                            f'[{r["identifier"]}]({r["url"]})',
                            links[record_key(r)]['original_level'],
                            f'[{r["later_material"]}]({r["later_source"]})',
                            r['first'],
                            r['second'],
                            r['adjudication'] or '—',
                            r['result'],
                            r['supported'],
                            r['current_lead'],
                        ]
                        for r in cases
                    ],
                ),
                'For Y0012, [the preprint](https://pubmed.ncbi.nlm.nih.gov/40654992/) is linked to [a later version](https://pubmed.ncbi.nlm.nih.gov/41998201/). Both remain in the [notice and version register](publication-status.csv).',
                'The batches used short selections, sometimes with missing text. Only three of the four additional assignments contained a substantive passage. '
                'Availability and agreement cannot demonstrate accuracy. No person reviewed the decisions.',
                '## How to trace each link',
                f'The [lookups]({base}/discovery.csv) and [response register]({base}/responses.csv) cover the 251 PubMed and four DOI records. '
                'The two older DOI differences were explicit aliases in the [first DOI handle](https://doi.org/api/handles/10.1001/jama.203.13.1095) '
                'and [second DOI handle](https://doi.org/api/handles/10.1001/jama.207.3.520). Neither supplied an abstract.',
                f'For the seven extra indexed DOIs and {sum(r["source"] == "Title search" for r in matches)} ranked candidates, '
                f'[compare all six fields]({base}/matches.csv) under the [additional matching plan](../docs/additional-abstracts.md). '
                f'{len(exact)} records have a single full match, including records which already had an abstract. '
                f'{len(near)} have a partial candidate with at least four matching fields. One partial candidate had an abstract. No partial candidate was used for a reading. The original citation identifiers remain unchanged.',
                f'For the first batch see [files]({base}/initial/files.csv), [line references]({base}/initial/lines.csv) and [votes]({base}/initial/readings.csv). '
                f'For the later batch see [files]({base}/additional/files.csv), [line references]({base}/additional/lines.csv) and [votes]({base}/additional/readings.csv).',
                '## Did the same requests return the same evidence?',
                availability_replay.findings(repeat),
                'The [verification guide](../docs/update.md#verify-the-availability-review) distinguishes replay of public decisions from checking locally retained inputs.',
            ]
        )
        + '\n'
    )


def products(d, queue):
    require(d['snapshot'].get('availability_version') == BASE.parent.name, 'Missing follow-up edition')
    discovery, matches, cases, trials = load_review(d)
    require(
        d['snapshot'].get('availability_replay_version') == availability_replay.BASE.parent.name,
        'Missing repeat edition',
    )
    repeat = availability_replay.replay(d, discovery, matches)
    work = worklist(d, queue, discovery, matches, cases, trials)
    return cases, {
        'catalog/unresolved-evidence.csv': as_csv(tuple(work[0]), work),
        'catalog/later-readings.csv': as_csv(tuple(cases[0]), cases),
        'catalog/availability.md': report(work, cases, matches, repeat),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true', help='Check the public register and decisions, offline')
    mode.add_argument('--repeat-source', type=Path, help='Check the second set of local responses')
    mode.add_argument('--source', type=Path, help='Also compare archived local bibliographic responses')
    mode.add_argument(
        '--repeat', type=Path, help='Repeat the same public requests in a fresh private directory'
    )
    args = parser.parse_args()
    d = json.loads((ROOT / 'catalog/polis.json').read_text(encoding='utf-8'))
    records, matches, cases, _ = load_review(d, raw=args.source)
    comparison = availability_replay.replay(d, records, matches, raw=args.repeat_source)
    print(
        f'Checked {comparison["requests"]} repeated requests and {len(comparison["changes"])} differences in ranking.'
    )
    n = sum(2 + bool(v['differences']) for v in cases)
    print(f'Checked {len(records)} search records, {len(matches)} candidate matches and {n} readings.')
    if args.repeat:
        target = private(args.repeat)
        target.mkdir(parents=True, mode=0o700, exist_ok=False)
        found = sources.lookup(d, sources.requests(), target, repeat=sources.fetch)
        for name, fields, data in [
            ('discovery.csv', sources.DISCOVERY, found[0]),
            ('matches.csv', sources.MATCH, found[1]),
        ]:
            (target / name).write_text(as_csv(fields, data), encoding='utf-8')
        require(found == (records, matches), 'Fresh lookup differs. Inspect the private records and ranks.')
        print('Public lookups reproduced the same reduced metadata, candidate ranks and document selection.')
    if args.source:
        print('Compared the original bibliographic captures and reconstructed the reduced fields.')
    if args.repeat_source:
        print('Compared the second capture with the archived repeat rankings and original selection.')


if __name__ == '__main__':
    main()
