"""Reconcile the aggregate host builds, public listing plan and supported repository records."""

from catalog import indexed, require
import denominators
import host_data as host
import symptom_coverage as symptoms
from host_extension import decision
from screening import as_csv

FIRST = 'First file'
EXTRA = 'Vaccine supplement'
OUTSIDE = 'Outside both files'
HELD = 'No local rows'
MATCHED = 'Paired support'
UNMATCHED = 'No paired support'
NOT_CHECKED = 'No sample comparison'
COLUMNS = (
    'accession',
    'database',
    'url',
    'study_ids',
    'role',
    'listed_access',
    'access_evidence',
    'analysis',
    'redistribution',
    'terms_url',
    'inventory',
    'local_file',
    'technical_status',
    'record_check',
    'record_pathway',
    'group_check',
    'named_report',
    'report_url',
    'report_check',
    'report_pathway',
    'cited_pmids',
    'sheet_rows',
    'selected',
    'retained',
    'labels',
    'strict_samples',
    'strict_labels',
    'genes',
    'assay_units',
    'comparison',
    'consistent',
    'confirmed',
    'confirmed_groups',
    'complete',
    'shared_material',
    'common_readers',
    'parent_status',
    'trial_checks',
    'plan_status',
    'note',
)
OTHER = {
    '10.17863/cam.126036': 'Unresolved study population. Review possible overlap with the other linked records before attributing rows.',
    '10.6084/m9.figshare.c.4181237': 'Collection record with unclear population. Check the individual files and contributors separately.',
    symptoms.PARENT: 'One member, the P0024 version 3 item. The collection adds no separate workbook. See symptom-coverage.md.',
}


def build(d, base=host.FROZEN):
    first = indexed(d['host_sources'], 'accession')
    checked = indexed(d['host_confirmation'], 'accession')
    qc = indexed(host.read_csv(base / 'series.csv', host.QC), 'accession')
    extra = indexed(d['host_extension'], 'accession')
    tasks = indexed(d['collation'], 'accession')
    rights = indexed(d['access'], 'accession')
    releases = indexed(d['releases'], 'accession')
    require(
        first.keys() == checked.keys() and not first.keys() & extra.keys() and qc.keys() <= first.keys(),
        'Inconsistent technical inventories',
    )
    repositories = {
        r['identifier']: r['database']
        for r in d['denominators']
        if r['selection'] == denominators.PRIMARY and r['database'] not in ('PubMed', 'ClinicalTrials.gov')
    }
    selected = first.keys() | extra.keys() | tasks.keys() | repositories.keys()
    records = indexed([r for r in d['assessments'] if r['identifier'] in selected], 'identifier')
    require(records.keys() == selected, 'Missing inventory record')
    result = []
    for acc in sorted(selected):
        row = records[acc]
        original = first.get(acc, {})
        paired = checked.get(acc, {})
        supplement = extra.get(acc, {})
        task = tasks.get(acc, {})
        release = releases.get(acc, {})
        access = rights.get(acc, {})
        require(row['database'] == repositories.get(acc, row['database']), 'Deposit database changed')
        if original:
            require(
                original['study_ids'] == row['study_ids'] == paired['study_ids']
                and original['report_pmid'] == paired['report_pmid']
                and original['consistent'] == paired['consistent'],
                'Mixed report and deposit scope',
            )
        data = qc.get(acc, supplement)
        kept = int(data['retained']) if data else 0
        if original:
            require(
                kept == original['retained']
                and (
                    not data
                    or all(int(data[k]) == original[k] for k in ('sheet_rows', 'selected', 'strict_samples'))
                ),
                'Incorrect primary technical counts',
            )
        if supplement:
            require(row['study_ids'] == [supplement['polis_id']], 'Supplement record identity differs')
        inventory = FIRST if original else EXTRA if supplement else OUTSIDE
        note = (
            original.get('note')
            or supplement.get('note')
            or task.get('next_step')
            or release.get('selection_note')
            or OTHER.get(acc, '')
        )
        if acc == 'FR-FCM-Z2NZ':
            note = 'Current metadata unconfirmed. ' + note
        if acc == symptoms.ITEM:
            note = ('One daily symptom workbook checked separately. Eight labels over eight days. '
                    'No individual crosswalk established. Collection links the same file. See symptom-coverage.md for terms.')
        if acc == 'GSE30550':
            note = 'Overlaps a subset already represented in GSE73072. Never count the two releases together.'
        if not kept:
            require(note, 'Missing explanation for a source without measurements')
        status = original.get('technical_status') or supplement.get('status') or 'outside technical audit'
        if data:
            require((status == 'linked') == bool(kept), 'Linked inventory lacks samples')
        reported = release.get('access') or ('Open' if row['data_access'] == 'open' else 'Unconfirmed')
        details = access.get('evidence_type', '')
        if not details:
            details = 'Public file checked' if data else 'Review record only'
        if acc == 'FR-FCM-Z2NZ':
            details = 'Metadata unconfirmed'
        if acc in (symptoms.PARENT, symptoms.ITEM):
            details = 'Public symptom file checked' if acc == symptoms.ITEM else 'Collection membership checked'
        totals = {
            k: int(data[k]) if data and data['status'] == 'linked' else None
            for k in ('labels', 'strict_samples', 'strict_labels', 'genes')
        }
        comparison = (MATCHED if paired.get('confirmed') else UNMATCHED) if original and kept else NOT_CHECKED
        entry = dict(
            accession=acc,
            database=row['database'],
            url=row['url'],
            study_ids=row['study_ids'],
            role=release.get('role', 'Review record'),
            listed_access=reported,
            access_evidence=details,
            analysis=access.get('analysis') or 'Undetermined',
            redistribution=access.get('redistribution') or 'Undetermined',
            terms_url=access.get('terms_url') or original.get('terms_url') or supplement.get('terms_url', ''),
            inventory=inventory,
            local_file=inventory if kept else HELD,
            technical_status=status,
            record_check='diagnostic only'
            if row['confirmation'] == 'supported' and row['confirmed_fields'] != 'yes'
            else decision(row),
            record_pathway=row['pathway'] if row['retained_fields'] == 'yes' else '',
            group_check=row['group_check'],
            named_report=original.get('report_pmid', ''),
            report_url=original.get('report_url', ''),
            report_check=paired.get('report_check', ''),
            report_pathway=original.get('report_pathway', ''),
            cited_pmids=row['cites_publications'],
            sheet_rows=int(data['sheet_rows']) if data else None,
            selected=int(data['selected']) if acc in qc else None,
            retained=kept,
            **totals,
            assay_units=data.get('assay_units', '') if kept else '',
            comparison=comparison,
            consistent=paired.get('consistent') if kept else None,
            confirmed=paired.get('confirmed') if kept else None,
            confirmed_groups=paired.get('groups', []),
            complete=paired.get('complete') if kept else None,
            shared_material=paired.get('shared_material',''),
            common_readers=paired.get('common_readers',[]),
            parent_status=paired.get('parent_status',[]),
            trial_checks=paired.get('trial_checks',[]),
            plan_status=task.get('status', ''),
            note=note,
        )
        if original and kept:
            require(
                0
                <= entry['complete']
                <= entry['confirmed']
                <= entry['consistent']
                <= entry['strict_samples']
                <= kept
                and bool(entry['confirmed']) == bool(entry['confirmed_groups'])
                and set(entry['confirmed_groups']) <= set(entry['study_ids']),
                'Invalid inventory comparison',
            )
        result.append({k: entry[k] for k in COLUMNS})
    return sorted(
        result,
        key=lambda r: (
            r['comparison'] != MATCHED,
            (FIRST, EXTRA, HELD).index(r['local_file']),
            r['record_pathway'] != 'infection' if r['comparison'] == MATCHED else False,
            -r['retained'],
            r['accession'],
        ),
    )


def products(d):
    if 'host_inventory' not in d:
        return {}
    return {'catalog/host-inventory.csv': as_csv(COLUMNS, d['host_inventory'])}
