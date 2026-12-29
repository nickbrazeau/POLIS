"""Reconstruct the fixed quality shortlist from the historical judgments and the local coverage audit."""

from collections import Counter, defaultdict
import csv
from hashlib import sha256
from html import escape
import io
import json
from string import Template

import bias_review
from catalog import ROOT, indexed, plain_cell, require
from linkage_sources import csv_rows
from render import GENERATED, table
from screening import as_csv

BASE = ROOT / 'data/review/history/2026-12-28.1/quality'
EDITION = BASE.parent.name
FREEZE = 'e8fd19113ca56447a103236d316043d922c580e467c825949f70af5a89b8a27d'
PRIORITY = {'Verify first', 'Verify once'}
DECISION = {'H': 'Set aside', 'U': 'Hold', 'X': 'Outside scope'}
PRIOR = bias_review.BASE


def digest(path):
    require(path.is_file() and not path.is_symlink(), 'Missing file in quality lock')
    return sha256(path.read_bytes()).hexdigest()


# Vote-dependent counts, phase judgments and display order may change after the lock.
# The public collection build verifies those live fields independently.
LIVE_FIELDS = {'paired_support', 'six_domains', 'deposit_phase_check', 'report_phase_check'}


def evidence_digest(name, text):
    if name == 'host-collection.csv':
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)
        fields = reader.fieldnames or []
        require(
            rows and LIVE_FIELDS.issubset(fields) and as_csv(fields, rows) == text,
            'Noncanonical host table',
        )
        by_accession = indexed(rows, 'accession')
        stable = [k for k in fields if k not in LIVE_FIELDS]
        text = as_csv(stable, [{k: by_accession[a][k] for k in stable} for a in sorted(by_accession)])
    return sha256(text.encode('utf-8')).hexdigest()


def check_archive():
    require(digest(BASE / 'freeze.json') == FREEZE, 'Quality lock changed. Create a new edition.')
    lock = json.loads((BASE / 'freeze.json').read_text())
    require(
        lock['edition'] == EDITION
        and lock['host_hash_scope'] == {'order': 'accession', 'excluded_live_fields': sorted(LIVE_FIELDS)}
        and not BASE.is_symlink()
        and {x.name for x in BASE.iterdir() if not x.name.startswith('.')}
        == lock['files'].keys() | {'freeze.json'}
        and all(digest(BASE / k) == v for k, v in lock['files'].items())
        and all(digest(ROOT / k) == v for k, v in lock['upstream'].items()),
        'Quality lock or prior evidence changed',
    )
    return lock


def check_frozen(snapshot, out):
    lock = check_archive()
    require(
        snapshot.get('quality_version') == lock['edition']
        and snapshot['bias_version'] == lock['bias_version']
        and snapshot['duke_version'] == lock['duke_version'],
        'Unexpected quality evidence edition',
    )
    for k, wanted in lock['tables'].items():
        require(
            evidence_digest(k, out['catalog/' + k]) == wanted,
            'Quality lock disagrees with ' + k,
        )
    return lock


def read(out, name):
    return list(csv.DictReader(io.StringIO(out[f'catalog/{name}.csv'])))


def assess(out, decisions, lock):
    reports = indexed(read(out, 'risk-of-bias'), 'item')
    groups = indexed(read(out, 'result-groups'), 'item')
    sources = indexed(csv_rows(PRIOR / 'sources.csv'), 'item')
    contexts = indexed(csv_rows(PRIOR / 'interpretation.csv'), 'item')
    earlier = indexed(read(out, 'controlled-shortlist'), 'item')
    domains, answers = defaultdict(dict), defaultdict(dict)
    for k, key, lookup in [('bias-domains', 'domain', domains), ('bias-items', 'question', answers)]:
        for r in read(out, k):
            item = r['item']
            require(
                item in reports and r['pmid'] == reports[item]['pmid'] and r[key] not in lookup[item],
                'Foreign or repeated assessment',
            )
            lookup[item][r[key]] = r['resolved']
    require(
        len(reports) == len(indexed(reports.values(), 'pmid')) == 31
        and indexed(decisions, 'item').keys()
        == reports.keys()
        == groups.keys()
        == domains.keys()
        == answers.keys()
        and len(earlier) == 3
        and all(earlier[i]['pmid'] == reports[i]['pmid'] for i in earlier),
        'Incomplete quality review',
    )
    result = []
    for d in decisions:
        for field, value in d.items():
            plain_cell(value, field, 'Quality decision')
        k = d['item']
        r, g = reports[k], groups[k]
        original = dict(r, people=r['repeat_people'])
        grade = bias_review.overall(original)
        priority = bias_review.priority(original, sources[k], contexts[k])
        decision = 'Shortlist' if priority in PRIORITY else DECISION.get(grade, 'Hold')
        require(
            d['pmid'] == r['pmid'] == g['pmid']
            and d['study_ids'] == r['study_ids'] == g['study_ids']
            and d['decision'] == decision
            and r['priority'] == priority
            and r['overall_code'] == grade
            and r['overall'] == bias_review.RISK[grade]
            and g['result_code'] == r['result_code']
            and g['target_group'] == r['target_group']
            and {name: r[name] for name in bias_review.DOMAINS} == domains[k]
            and dict(enumerate(r['responses'], 1)) == {int(n): v for n, v in answers[k].items()}
            and d['basis']
            and d['next_check']
            and d['availability'],
            'Decision or appraisal differs for ' + k,
        )
        author, _, year = r['citation'].rsplit(' ', 2)
        result.append(
            dict(
                item=k,
                study_ids=d['study_ids'],
                study=d['study'],
                report=author + ' ' + year,
                pmid=d['pmid'],
                decision=d['decision'],
                availability=d['availability'],
                outcome=r['outcome'],
                exposure=r['result_exposure'],
                target=r['target_group'],
                population=r['population'],
                window='Two planned references and four later observations' if k == 'J047' else r['window'],
                repeat_people=r['repeat_people'],
                evidence=r['repeat_evidence'],
                risk=r['overall'],
                **{name: bias_review.RISK[r[name]] for name in bias_review.DOMAINS},
                missing_review='Reopened' if k == 'J047' else 'Original assessment',
                earlier_shortlist='Yes' if k in earlier else 'No',
                basis=d['basis'],
                next_check=d['next_check'],
                overlap=r['overlap'],
                source_level='Archived article notes and abstract' if k == 'J039' else r['source_level'],
                source=r['publication_url'],
                full_text=r['source_url'],
            )
        )
    kept = [r for r in result if r['decision'] == 'Shortlist']
    require(
        [r['item'] for r in kept] == lock['members']
        and [r['study_ids'] for r in kept] == lock['priorities']
        and [r['item'] for r in kept if r['availability'] == 'Matched RNA'] == lock['local_rna']
        and len(set(lock['priorities'])) == len(kept)
        and all(r['repeat_people'] and r['risk'] == 'Some concerns' for r in kept),
        'Unexpected priority group or double-counted cohort',
    )
    return result, sum(map(len, domains.values())), sum(map(len, answers.values()))


def verify_counts(audit, out):
    host = indexed(read(out, 'host-collection'), 'accession')
    release = indexed(read(out, 'linkage-series'), 'accession')
    outcome = json.loads(out['catalog/linkage-summary.json'])
    index, duke, walters = outcome['collection'], outcome['duke'], outcome['walters']
    a, v, d, w = (audit[k] for k in ('collection', 'validation', 'duke', 'walters'))
    require(
        len(host) == a['series'] == len(index['series'])
        and a['samples'] == index['rows'] == sum(int(r['samples']) for r in host.values())
        and all(
            int(r['samples']) == index['series'][k]['rows'] == int(release[k]['collection_rows'])
            and r['analysis'] == r['redistribution'] == 'Undetermined'
            for k, r in host.items()
        )
        and a['controlled'] == index['exposure']['controlled infection group']
        and a['linked'] == outcome['linked_collection_rows'] == d['rna'] + w['rna']
        and a['no_series'] + a['linked'] == a['samples']
        and a['matched_rows'] + a['person_only'] == a['linked']
        and a['person_only'] == index['relation']['episode_only']
        and a['distinct_visits'] == w['visits'] + duke['paired']
        and a['matched_rows'] == w['same_day'] + duke['paired']
        and (w['people'], w['rna'], w['same_day'], w['strict'], w['visits'], w['zero'])
        == (
            walters['people'],
            walters['retained'],
            walters['day_pairs'],
            walters['strict_pairs'],
            walters['clinical_visits'],
            walters['observed']['zero_unresolved'],
        )
        and not walters['measurement']['tested_visit_count_verified']
        and outcome['exact_same_time_pairs'] == 0,
        'Collection or clinical denominator changed',
    )
    require(
        v['planned_slots'] == v['people'] * 6
        and v['observed_slots'] + v['missing_baselines'] == v['planned_slots']
        and v['complete'] + v['missing_baselines'] == v['people'] == duke['labels']
        and v['matched_profiles']
        == duke['aliases']['GSE30550']['identical_array']
        == duke['aliases']['GSE52428']['identical_array']
        and v['original_deposit'] == sum(duke['aliases']['GSE30550'].values())
        and v['matched_profiles'] == sum(n * v[f'people_with_{n}_profiles'] for n in (14, 15, 16)),
        'Davenport or deposit denominators changed',
    )
    for scope in ('window', 'full'):
        z = d[scope]
        require(
            z['scheduled']['pairs'] == z['numeric']['pairs'] + z['bound']['pairs']
            and all(
                0 <= r['repeated'] <= r['people'] <= v['people'] and r['people'] + r['repeated'] <= r['pairs']
                for r in z.values()
            )
            and all(
                z['hour'][k] <= z['explicit'][k] <= z['numeric'][k] <= z['scheduled'][k]
                for k in ('pairs', 'people', 'repeated')
            )
            and all(v <= d['full'][k][m] for k, row in z.items() for m, v in row.items()),
            'Visit groups are not nested or a denominator is inconsistent',
        )
    for metric, field in [
        ('numeric', 'numeric_followup'),
        ('explicit', 'reprinted'),
        ('hour', 'same_reported_hour'),
    ]:
        z = d['full'][metric]
        require(
            duke['measurement'][field]
            == dict(pairs=z['pairs'], people=z['people'], people_with_repeats=z['repeated']),
            'Full Duke linkage changed',
        )
    require(
        d['full']['scheduled']['pairs'] == sum(duke['followup'].values())
        and d['full']['reference']['pairs'] == sum(duke['reference'].values())
        and d['window']['reference']['pairs'] + v['missing_baselines'] == 2 * v['people']
        and d['window']['scheduled']['pairs'] == 2 * v['people'],
        'Reference or scheduled window changed',
    )


def summary(rows, domains, answers, audit, lock):
    counts = Counter(row['risk'] for row in rows)
    return dict(
        edition=EDITION,
        frozen_utc=lock['as_of_utc'],
        bias_edition=lock['bias_version'],
        linkage_edition=lock['duke_version'],
        lock_sha256=FREEZE,
        assessment='AI review. No human sign-off. The roster fixes verification priorities only.',
        outcomes=len(rows),
        domains=domains,
        answers=answers,
        decisions=dict(Counter(r['decision'] for r in rows)),
        risk={k: counts[k] for k in bias_review.RISK.values()},
        repeat_counts=sum(bool(r['repeat_people']) for r in rows),
        low_risk_items=[r['item'] for r in rows if r['risk'] == bias_review.RISK['L']],
        members=lock['members'],
        local_rna=lock['local_rna'],
        reopened_missing_data=[r['item'] for r in rows if r['missing_review'] == 'Reopened'],
        use=lock['clinical_use'],
        **audit,
    )


def guide(rows, s):
    chosen = [r for r in rows if r['decision'] == 'Shortlist']
    return (
        '\n\n'.join(
            [
                GENERATED + '# Study quality and data availability',
                f'**Locked 28 December 2026 · {EDITION}** · [Summary dashboard](quality-lock.html) · [31 decisions](quality-lock.csv) · [Counts](quality-summary.json) · [Selection rules](../docs/quality-lock.md) · [Outcome review](risk-of-bias.html)',
                '**Three outcomes merit verification. None met the low-risk criteria.** Only the Davenport validation series has local RNA data that correspond to the selected result. All three retain some concerns. No human has signed off. No pooled analysis is supported.',
                '## Verification shortlist',
                table(
                    [
                        'Study and result',
                        'Eligible group',
                        'Repeat contributors',
                        'Available evidence',
                        'Next check',
                    ],
                    [
                        [
                            f'[{r["report"]}]({r["source"]}) · [{r["item"]}](risk-of-bias.html#{r["item"]}) · {r["outcome"]}',
                            r['population'],
                            r['repeat_people'],
                            r['availability'] + '. ' + r['basis'],
                            r['next_check'],
                        ]
                        for r in chosen
                    ],
                ),
                '**Correction to Davenport.** [Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC4281383/#Tab1) and the RNA files agree on 101 of 102 planned slots. Sixteen of 17 people have all six results. One lacks the first baseline. All have repeated measurements. The earlier missing-data judgment assumed complete records and needs reassessment. Count the reused Huang group once. The separate Oxford discovery cohort is outside this validation result.',
                '## How much viral data accompany the RNA?',
                'Only two cohorts have a verified clinical series in the combined collection. Of 5,541 samples across 19 RNA series, 972 link to a participant. Of these, 702 match 448 distinct clinical visits by day or schedule. Another 270 link only to the participant. A visit can represent a reference, a limit or an unresolved value.',
                '### One Duke cohort, two overlapping windows',
                'The published validation visits are a subset of the full Duke DEE2 cohort. Each column reports successively narrower levels of evidence. Do not add rows or combine windows.',
                table(
                    [
                        'Follow-up evidence',
                        'Full Duke pairs',
                        'People',
                        'People with repeats',
                        'Davenport pairs',
                        'People',
                        'People with repeats',
                    ],
                    [
                        [
                            label,
                            *[
                                s['duke'][scope][key][name]
                                for scope in ('full', 'window')
                                for name in ('pairs', 'people', 'repeated')
                            ],
                        ]
                        for key, label in [
                            ('scheduled', 'Scheduled follow-up'),
                            ('numeric', 'Numeric titer'),
                            ('explicit', 'Also printed with units'),
                            ('hour', 'Also matched by reported hour'),
                        ]
                    ],
                ),
                'For the full series, 85 of 118 follow-up pairs have only an upper limit. In the validation window, 20 of 34 have only a limit. The other RNA samples need not match a scheduled follow-up. The [companion table](https://pmc.ncbi.nlm.nih.gov/articles/PMC5126380/#T1) identifies log₁₀ TCID₅₀/mL for a selected subset. The scale is inferred for the other numeric pairs. Exact collection times remain unverified. The published risk assessment does not grade this new linkage.',
                '### Other decisions',
                '**Walters 2025** has 541 strict RNA matches covering 296 distinct visits. Neither the tested visit count nor the meaning of 168 zeros is resolved. The selected risk assessment concerns serum proteins. [FLU010](risk-of-bias.html#C174) is placebo only for the primary single-cell comparison and lacks a verified clinical key. [The Gambia](../docs/linkage.md#separate-vaccine-follow-up) has baseline RNA with later vaccine shedding outside the repeated collection.',
                'The [earlier shortlist](controlled-quality.md) assessed participant accounting in Muller, Shetty and Park. Those reports remain on hold here. The 11 vaccine recipients in Lillie are distinct from its symptom analysis of controls. Separate outcomes never inherit a study-wide grade.',
                '[Underlying data checks](../docs/quality-lock.md) · [Study-level links](linkage.html) · [RNA collection](host-collection.csv) · [Source manifest](../data/review/history/2026-12-28.1/quality/freeze.json)',
            ]
        )
        + '\n'
    )


def dashboard(rows, s):
    """A portable, script-free view of the same decisions and checked denominators."""

    def card(row):
        priority = row['decision'] == 'Shortlist'
        label = row['availability'] if priority else row['decision']
        style = ' matched' if row['availability'] == 'Matched RNA' else ''
        r = {key: escape(str(value)) for key, value in row.items()}
        count = ''
        if priority:
            count = f'<span class="count"><b>{r["repeat_people"]}</b> with repeats</span>'
        extra = {
            'J047': 'Table 1 and the local arrays agree on 101 of 102 planned results. Sixteen people have all six. The earlier missing-data judgment needs review.',
            'J039': 'The archived reading and abstract support 11 allergic and 14 nonallergic participants. The publisher PDF was unavailable for this recheck.',
            'J032': 'The count applies to the main group of vaccine recipients only. Complete paired T-cell records remain unverified.',
        }.get(row['item'])
        note = f'<p>{escape(extra)}</p>' if extra else ''
        repeat = (
            (r['repeat_people'] + ' with repeats')
            if r['repeat_people']
            else 'No eligible count'
            if row['decision'] == 'Outside scope'
            else 'No verified repeat count'
        )
        return (
            f'<details class="study" id="{r["item"]}"><summary>'
            f'<span class="identity"><b>{r["report"]}</b><span class="subject">{r["outcome"]}</span></span>'
            f'{count}<span class="tag{style}">{escape(label)}</span></summary>'
            f'<div class="detail"><b>{r["study"]} · {r["exposure"]}</b>'
            f'<p>{r["population"]} · {repeat}</p><p>{r["basis"]}</p>{note}'
            f'<p><strong>Next check</strong> · {r["next_check"]}</p>'
            f'<div class="detail-foot"><span>{r["item"]} · {r["risk"]}</span>'
            f'<a href="{r["source"]}" target="_blank" rel="noopener noreferrer">PubMed {r["pmid"]} ↗</a>'
            '</div></div></details>'
        )

    def cell(scope, key):
        segments = []
        for unit, label in [('pairs', 'Pairs'), ('people', 'People'), ('repeated', 'Repeat')]:
            count = s['duke'][scope][key][unit]
            maximum = s['duke']['full']['numeric'][unit]
            require(0 <= count <= maximum and maximum > 0, 'Invalid chart scale')
            segments.append(
                f'<span class="mark {unit}" data-unit="{label}">'
                f'<span class="track" aria-hidden="true"><i class="fill" style="--amt:{100 * count / maximum:.3f}%"></i></span>'
                f'<span>{count}</span></span>'
            )
        return '<td>' + ''.join(segments) + '</td>'

    chart = '\n'.join(
        f'<tr><th scope="row">{label}</th>{cell("full", k)}{cell("window", k)}</tr>'
        for k, label in [
            ('numeric', 'Numeric titer'),
            ('explicit', 'Explicit units'),
            ('hour', 'Matching hour'),
        ]
    )
    c, d = s['collection'], s['decisions']
    return Template((ROOT / 'templates/quality-lock.html').read_text(encoding='utf-8')).substitute(
        edition=s['edition'],
        outcomes=s['outcomes'],
        priorities=d['Shortlist'],
        low=s['risk']['Low risk'],
        local=len(s['local_rna']),
        held=d['Hold'],
        aside=d['Set aside'],
        outside=d['Outside scope'],
        cards='\n'.join(card(r) for r in rows if r['decision'] == 'Shortlist'),
        other_cards='\n'.join(card(r) for r in rows if r['decision'] != 'Shortlist'),
        chart=chart,
        linked=f'{c["linked"]:,}',
        samples=f'{c["samples"]:,}',
        matched=f'{c["matched_rows"]:,}',
        visits=f'{c["distinct_visits"]:,}',
    )


def products(snapshot, out):
    lock = check_frozen(snapshot, out)
    rows, domains, answers = assess(out, csv_rows(BASE / 'decisions.csv'), lock)
    audit = json.loads((BASE / 'audit.json').read_text())
    verify_counts(audit, out)
    s = summary(rows, domains, answers, audit, lock)
    return {
        'catalog/quality-lock.csv': as_csv(tuple(rows[0]), rows),
        'catalog/quality-summary.json': json.dumps(s, indent=2, ensure_ascii=False) + '\n',
        'catalog/quality-lock.md': guide(rows, s),
        'catalog/quality-lock.html': dashboard(rows, s),
    }
