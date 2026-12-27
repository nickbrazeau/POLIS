"""Identify FLU010 assay records without manufacturing a clinical crosswalk."""

from collections import Counter, defaultdict
import csv
import gzip
import re
from zipfile import ZipFile

from catalog import require
from linkage_sources import csv_rows, unique
from visit_sources import SINGLE, BULK, ATAC, PROJECTS

CODES = r'[0-9a-f]{16}'
ARMS = {'PLACEBO', 'MVA-NP+M1'}
DAYS = {'D-1', 'D28'}
OLD = 'old/comparison_of_influenza_MAGICAL_results.R'
CURRENT = 'home/Bulk_RNA-Seq/11.compare_correlations_between_scRNA_and_naive.R'


def bulk_geo(lines):
    row = None
    for line in lines:
        field, _, v = line.strip().partition(' = ')
        if field == '^SAMPLE':
            if row:
                yield row
            row = {'geo': v}
            continue
        if row is None:
            continue
        if field == '!Sample_title':
            item, _, arm = v.partition(';')
            require('column' not in row and re.fullmatch(CODES, item.strip()), 'Malformed bulk title')
            row.update(column=item.strip(), arm=arm.strip())
        elif field in {'!Sample_description', '!Sample_relation', '!Sample_characteristics_ch1'}:
            key, _, value = v.partition(': ')
            if key in {'Library name', 'BioSample', 'SRA', 'treatment'}:
                require(key not in row, 'Repeated bulk metadata field')
                row[key] = value
    if row:
        yield row


def bulk_header(inputs):
    with gzip.open(inputs / 'ff-rsem.txt.gz', 'rt') as f:
        first, *columns = next(csv.reader(f, delimiter='\t'))
    with (inputs / 'GSE299820.soft').open(encoding='utf-8') as f:
        geo = unique(bulk_geo(f), lambda r: r['geo'])
    require(
        first == 'gene_id'
        and len(columns) == len(geo) == len(set(columns))
        and unique(geo.values(), lambda r: r['column']).keys() == set(columns),
        'Bulk counts and GEO titles disagree',
    )
    return geo


def check_project(inputs, project, geo=None):
    """Require independent run, experiment and specimen agreement before using any alias."""
    ena = unique(csv_rows(inputs / (project + '.tsv'), '\t'), lambda r: r['run_accession'])
    sra = unique(csv_rows(inputs / (project + '-sra.csv')), lambda r: r['run'])
    bio = unique(csv_rows(inputs / (project + '-biosample.csv')), lambda r: r['sample'])
    require(
        len(ena) == PROJECTS[project]
        and ena.keys() == sra.keys()
        and unique(ena.values(), lambda r: r['sample_accession']).keys() == bio.keys(),
        'NCBI and ENA project coverage differs',
    )
    unique(ena.values(), lambda r: r['experiment_accession'])
    result = []
    for run, r in ena.items():
        n = sra[run]
        sample = r['sample_accession']
        b = bio[sample]
        lib = r['library_name']
        alias = r['sample_alias']
        require(
            r['study_accession'] == n['project'] == project
            and n['sample'] == sample
            and n['experiment'] == r['experiment_accession']
            and n['experiment_alias'] == r['experiment_alias']
            and n['library'] == lib
            and b['arm'] in ARMS,
            'NCBI / ENA or treatment disagreement',
        )
        if project == BULK:
            require(lib in geo and n['sample_alias'] == lib and not alias, 'Conflicting GEO reference')
            g = geo[lib]
            require(
                g['BioSample'] == 'https://www.ncbi.nlm.nih.gov/biosample/' + sample
                and g['SRA'] == 'https://www.ncbi.nlm.nih.gov/sra?term=' + n['experiment']
                and g['arm'] == g['treatment'] == b['arm']
                and g['Library name'] == g['column']
                and not b['day']
                and not b['isolate'],
                'Bulk specimen or group disagreement',
            )
            alias = g['column']
        else:
            require(
                alias == n['sample_alias'] == r['experiment_alias']
                and re.fullmatch(CODES, alias)
                and alias in b['title_codes'].split('|')
                and b['day'] in DAYS
                and re.fullmatch(CODES, b['isolate']),
                'Ambiguous single-cell sample',
            )
        result.append(
            dict(
                project=project,
                run=run,
                experiment=n['experiment'],
                biosample=sample,
                geo=lib if project == BULK else '',
                count_column=alias if project == BULK else '',
                sample_alias=r['sample_alias'],
                library_name=lib,
                arm=b['arm'],
                visit_label=b['day'],
                isolate_label=b['isolate'],
                atac_alias_overlap='',
                library_as_alias_check='',
            )
        )
    return unique(result, lambda r: r['count_column'] or r['sample_alias'])


def compare_fields(r, other):
    arm = r['arm'] == other['arm']
    visit = r['visit_label'] == other['visit_label']
    return {
        (True, True): 'same_arm_day',
        (False, True): 'different_arm',
        (True, False): 'different_day',
        (False, False): 'different_both',
    }[arm, visit]


def label_patterns(rows):
    """Count repeated archive labels, without asserting participant identities or QC membership."""
    groups = defaultdict(list)
    for r in rows:
        groups[r['isolate_label']].append(r)
    counts = Counter()
    for records in groups.values():
        arms = {r['arm'] for r in records}
        require(len(arms) == 1, 'Inconsistent isolate treatment')
        days = [r['visit_label'] for r in records]
        if len(set(days)) < len(days):
            counts['with_repeated_day'] += 1
        elif set(days) == DAYS:
            counts['one_each_placebo' if arms == {'PLACEBO'} else 'one_each_vaccine'] += 1
        else:
            counts['one_visit'] += 1
    return dict(total=len(groups), **counts)


def check_comments(old, current, single):
    """Retain the old comment literally and separately. Never translate it to a measured result."""
    text = current[115]
    require(re.fullmatch(r'relevant_aliquots\s*<-\s*c\(.+\)\s*', text), 'Changed analysis list')
    listed = re.findall('"(' + CODES + ')"', text)
    require(
        len(set(listed)) == len(listed) == 12 and set(listed) <= single.keys(),
        'Unrecognized aliquot list',
    )
    index = defaultdict(list)
    for name in listed:
        r = single[name]
        require(r['arm'] == 'PLACEBO', 'Unexpected arm in secondary list')
        index[r['isolate_label']].append(r)
    out = []
    for line in range(462, 468):
        m = re.fullmatch(r'# Sample \d+ - (' + CODES + r') - (HVL|LVL)\s*', old[line - 1])
        require(m and m[1] in index, 'Unexpected comment or code outside the secondary list')
        rows = unique(index.pop(m[1]), lambda r: r['visit_label'])
        require(rows.keys() == DAYS, 'Unpaired historical comment')
        require(
            {n for n, r in single.items() if r['isolate_label'] == m[1]}
            == {r['sample_alias'] for r in rows.values()},
            'Extra records for comment code',
        )
        out.append(
            dict(
                isolate_label=m[1],
                baseline_biosample=rows['D-1']['biosample'],
                day28_biosample=rows['D28']['biosample'],
                comment_token=m[2],
                comment_line=line,
                source=OLD,
                listed_in=CURRENT,
                status='historical_comment_only',
                analysis_use='exclude',
            )
        )
    require(not index, 'Some listed labels lack a historical comment')
    return out


def review_code(path, single):
    with ZipFile(path) as z:

        def script(name):
            paths = [p for p in z.namelist() if p.endswith('/Vaccitech_Paper/' + name)]
            require(len(paths) == 1, 'Unexpected author archive')
            return z.read(paths[0]).decode('utf-8-sig').splitlines()

        require(
            not {n.split('/')[-1] for n in z.namelist()}
            & {
                'Vaccitech_Original_Metadata_Sheet.csv',
                'all_metadata_sheet.tsv',
                'bulk_RNA_viral_load.tsv',
            },
            'New author metadata inputs require review',
        )
        return check_comments(script(OLD), script(CURRENT), single)


def build(inputs):
    bulk = check_project(inputs, BULK, bulk_header(inputs))
    single = check_project(inputs, SINGLE)
    atac = check_project(inputs, ATAC)
    leads = review_code(inputs / 'clinical-index.zip', single)
    require(not bulk.keys() & single.keys(), 'New bulk to single-cell alias overlap requires review')
    checks = Counter()
    for alias, row in single.items():
        match = atac.get(alias)
        if match:
            require(
                compare_fields(row, match) == 'same_arm_day'
                and row['isolate_label'] == match['isolate_label'],
                'RNA and accessibility disagree',
            )
        row['atac_alias_overlap'] = bool(match)
        library = row['library_name']
        require(library in single and library != alias, 'Recheck distinct sample and library fields')
        check = compare_fields(row, single[library])
        row['library_as_alias_check'] = check
        checks[check] += 1
    summary = dict(
        bulk_columns=len(bulk),
        single_records=len(single),
        atac_records=len(atac),
        confirmed_run_records=sum(map(len, [bulk, single, atac])),
        bulk_arms=dict(Counter(r['arm'] for r in bulk.values())),
        single_arms=dict(Counter(r['arm'] for r in single.values())),
        single_labels=label_patterns(single.values()),
        single_atac_shared_aliases=len(single.keys() & atac.keys()),
        bulk_single_shared_aliases=0,
        distinct_libraries=len({r['library_name'] for r in single.values()}),
        own_library_matches=0,
        library_as_alias=dict(checks),
        historical_comments=len(leads),
        listed_samples=len(leads) * 2,
        confirmed_clinical_links=0,
    )
    return {
        'flu010_assays.csv': [*bulk.values(), *single.values()],
        'flu010_excluded_comments.csv': leads,
    }, summary
