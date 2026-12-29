#!/usr/bin/env python3
"""Build the synchronized POLIS catalog offline, or verify it with --check."""

import argparse
from hashlib import sha256
import json
import sys

from catalog import ROOT, BASE, REVIEW, catalog
import discovery
import population_checks
import field_audit
import review_report
import supplement_report
import title_audit
import recheck_report
import host_links
import host_extension
import host_inventory
import host_collection
import reference_coverage
import expanded_coverage
import expanded_report
import citation_coverage
import citation_report
import controlled_coverage
import controlled_report
import bias_report
import linkage_report
import quality_lock
import rna_quality
import rna_adjudication
import reference_authors
import supplementary_records
import supplementary_review
import phases
import repetition
import symptom_coverage
import availability
import overview
import registry_audit
import confirmation
import denominators
from figure import render_figure
from render import (
    compact,
    front_page,
    detailed_records,
    render_html,
    main_catalog,
    population_guide,
    collation_index,
    study_index,
    review_progress,
    shortlist_page,
    selection_flow,
)
from screening import QUEUE, as_csv, reconcile
from shortlist import FIELDS as SHORTLIST
from relationships import crosswalk, scope_triage


def checksums(outputs):
    """Hash public inputs and generated products with stable, repository-relative names."""
    names = ['data/' + name + '.csv' for name in BASE]
    names += ['data/review/' + name + '.csv' for name in REVIEW + ['decisions']]
    names += [
        'data/review/run.json',
        'data/review/snapshot.json',
        'data/review/metadata_audit.json',
        'data/review/report_checks.json',
    ]
    names += ['templates/' + name for name in ('app.js', 'style.css', 'index.html', 'reading.html','citation-queue.html','controlled-quality.html','risk-of-bias.html','linkage.html','quality-lock.html','rna-quality.html')]
    # Portable HTML snapshots are reviewed inputs, separate from the generated catalog.
    names += [
        f'catalog/dashboards/{name}.html'
        for name in ('summary', 'study-quality', 'rna-quality', 'rna-decisions')
    ]
    names += ['LICENSE.md', 'LICENSES/MIT.txt', 'LICENSES/CC-BY-4.0.txt']
    names += [
        '.gitattributes',
        '.gitignore',
        'CHANGELOG.md',
        'CITATION.cff',
        'CONTRIBUTING.md',
        'Makefile',
        'requirements-host.txt',
        'data/schema.json',
    ]
    for pattern in (
        'data/*.md',
        'data/review/*.md',
        'docs/*.md',
        'docs/quality/*.csv',
        'scripts/*.py',
        'tests/*.py',
        'data/review/history/**/*.csv',
        'data/review/history/**/*.json',
    ):
        names.extend(p.relative_to(ROOT).as_posix() for p in ROOT.glob(pattern) if p.is_file())
    files = {name: (ROOT / name).read_bytes() for name in names}
    files.update({name: contents.encode('utf-8') for name, contents in outputs.items()})
    return ''.join(f'{sha256(files[name]).hexdigest()}  {name}\n' for name in sorted(files))


def products(d):
    svg = render_figure(d)
    queue, _ = reconcile(d)
    supplement = {}
    if d.get('assessments'):
        state = supplementary_records.verify(d, queue)
        supplement.update(supplementary_records.products(d, queue, state))
        if d['snapshot'].get('supplementary_version') != supplementary_review.BASE.parent.name:
            raise ValueError('Missing supplementary reading archive version')
        readings, batches = supplementary_review.published(d, state)
        d = {**d, **supplementary_review.display(readings)}
        comparison = expanded_coverage.replay(d, queue, readings)
        d['expanded_search'] = expanded_report.summary(comparison)
        if d['snapshot'].get('expanded_search_version') != d['expanded_search']['edition']:
            raise ValueError('Missing expanded search archive version')
        supplement.update(expanded_report.products(comparison))
        checked = citation_coverage.replay(d, queue, state, readings, comparison)
        d['citation_search'] = citation_report.summary(checked)
        if d['snapshot'].get('citation_search_version') != d['citation_search']['archive']:
            raise ValueError('Missing citation archive version')
        if d['snapshot'].get('phase_version') != phases.BASE.parent.name:
            raise ValueError('Missing phase review archive version')
        phase_rows, phase_votes = phases.published(d, state, readings)
        supplement.update(phases.products(phase_rows, phase_votes))
        d['phase_review'] = phase_rows
        if d['snapshot'].get('repetition_version') != repetition.BASE.parent.name:
            raise ValueError('Missing within-person evidence version')
        d['repeat_review'] = repetition.published(phase_rows)
        supplement.update(repetition.products(d, d['repeat_review'], phase_rows))
        controlled = controlled_coverage.replay(comparison['current'], checked['network'])
        evidence, stats, disposition = controlled_report.products(controlled)
        if d['snapshot'].get('controlled_version') != stats['edition']:
            raise ValueError('Missing controlled infection assessment version')
        d['controlled_review'] = stats
        supplement.update(evidence)
        supplement.update(citation_report.products(checked, disposition, stats['edition']))
        supplement.update(symptom_coverage.products(d))
        d['later_readings'], available = availability.products(d, queue)
        supplement.update(available)
        supplement.update(supplementary_review.products(d, readings, batches))
        if d['snapshot'].get('collection_version') != host_collection.BASE.parent.name:
            raise ValueError('Missing collection archive version')
        d['host_collection'] = host_collection.check_published(d, phase_rows)
        supplement.update(host_collection.products(d, phase_rows, d['host_collection']))
        outcomes, d['bias_review'] = bias_report.products(d, evidence)
        supplement.update(outcomes)
    out = {
        'README.md': front_page(d, (ROOT / 'README.md').read_text(encoding='utf-8')),
        'catalog/figure-1.svg': svg,
        'catalog/selection-flow.svg': selection_flow(d),
        'catalog/polis.json': json.dumps(compact(d), ensure_ascii=False, indent=2) + '\n',
        'catalog/study-index.csv': study_index(d),
        'catalog/populations.md': population_guide(d),
        'catalog/relationships.csv': crosswalk(d),
        'catalog/scope-triage.csv': scope_triage(d),
        'catalog/index.html': render_html(d, svg),
        'catalog/evidence.md': detailed_records(d),
        'catalog/README.md': main_catalog(d),
        'catalog/collation.csv': collation_index(d),
        'catalog/screening.csv': as_csv(QUEUE, queue),
        'catalog/shortlist.csv': as_csv(SHORTLIST, d['reading_list']),
        'catalog/shortlist.md': shortlist_page(d, queue),
        'catalog/review-progress.md': review_progress(d, queue),
    }
    out.update(discovery.products(d, queue))
    out.update(population_checks.products(d))
    out.update(field_audit.products(d))
    out.update(review_report.products(d))
    if d.get('assessments'):
        out.update(supplement_report.products(d, queue))
        out.update(title_audit.products(d))
        out.update(recheck_report.products(d))
        out.update(host_links.products(d))
        out.update(registry_audit.products(d))
        out.update(confirmation.products(d))
        out.update(denominators.products(d))
        out.update(host_extension.products(d))
        out.update(host_inventory.products(d))
        out.update(reference_coverage.products(d, queue))
        out.update(supplement)
        out['catalog/overview.md'] = overview.report(d, out['catalog/reference-recovery.csv'])
        out.update(linkage_report.products(d['snapshot'], out))
        out.update(quality_lock.products(d['snapshot'], out))
        out.update(rna_quality.products(d['snapshot'], out))
        rna_adjudication.verify_review()
        out.update(reference_authors.products(d, out))
    out['catalog/SHA256SUMS'] = checksums(out)
    return out


def write(outputs, check=False, root=ROOT):
    pending = []
    for filename, content in outputs.items():
        path = root / filename
        desired = content.encode('utf-8')
        if path.is_file() and path.read_bytes() == desired:
            continue
        pending.append(filename)
        if not check:
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(desired)
    return pending


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--check', action='store_true', help='Report stale or missing files without writing'
    )
    args = parser.parse_args()
    data = catalog()
    outputs = products(data)
    pending = write(outputs, check=args.check)
    if pending and args.check:
        print('Missing or stale catalog products\n' + '\n'.join(pending), file=sys.stderr)
        return 1
    stats = data['metrics']
    print(
        f'Validated {stats["catalog_records"]} records, {stats["release_records"]} resources, '
        f'{stats["population_claims"]} population claims and {stats["evidence_sources"]} sources.'
    )
    print(
        f'All {len(outputs)} products match.'
        if args.check
        else f'Updated {len(pending)} of {len(outputs)} products.'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
