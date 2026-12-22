"""Standalone, accessible vector figure drawn from curated study and release rows."""
from collections import defaultdict
from html import escape

COLUMNS = [
    ('Array', 'Microarray'),
    ('Bulk RNA', 'Bulk RNA-seq'),
    ('Other RNA', 'Targeted RNA|Gene expression'),
    ('Small RNA', 'Small RNA'),
    ('scRNA', 'Single-cell RNA'),
    ('Chromatin', 'Chromatin'),
    ('DNA methyl.', 'Methylation'),
    ('Proteins', 'Proteomics|Targeted proteins|Cytokines'),
    ('Metabolites', 'Metabolomics|Targeted metabolites'),
    ('CyTOF', 'Mass cytometry'),
    ('Repertoire', 'Repertoire'),
    ('Wearables', 'Wearables'),
    ('Microbiome', 'Microbiome'),
]
MARKS = {
    'open': ('#057668', 'Public listing'),
    'managed': ('#384cad', 'Managed dataset'),
    'registration': ('#1c718a', 'Registration'),
    'request': ('#a04b17', 'Author request'),
    'derived': ('#6b42a2', 'Derived files'),
    'check': ('#9c6706', 'Verify link or access'),
    'reported': ('#6a7782', 'Reported or planned'),
}


def matrix(data):
    """Markers describe evidence routes. Presence alone never implies pool eligibility."""
    releases, requests = defaultdict(list), defaultdict(list)
    for record in data['releases']:
        for pid in record['study_ids']:
            releases[pid].append(record)
    for record in data['requests']:
        if record['channel'] == 'Corresponding author':
            for pid in record['study_ids']:
                requests[pid].append(record)
    output = []
    for r in data['studies']:
        pid = r['polis_id']
        if r['disposition'] in ('Excluded', 'Watch', 'Anchor', 'Pipeline'):
            continue
        cells = []
        for _, fields in COLUMNS:
            matches = set(fields.split('|')).intersection(r['modalities'])
            cell = set()
            for record in releases[pid]:
                if not matches.intersection(record['modalities']):
                    continue
                role, access = record['role'], record['access']
                if role == 'Dataset':
                    cell.add(
                        {'Open': 'open', 'Managed': 'managed', 'Registration': 'registration'}.get(
                            access, 'check'
                        )
                    )
                elif role == 'Derived' and access == 'Open':
                    cell.add('derived')
                elif role == 'Hold':
                    cell.add('check')
            if cell.intersection(('open', 'managed', 'registration')):
                cell -= {'check', 'derived'}
            if matches and not cell:
                cell.add(
                    'request'
                    if any(matches.intersection(t['modalities']) for t in requests[pid])
                    else 'reported'
                )
            cells.append([m for m in MARKS if m in cell])
        if any(cells):
            output.append((r, cells))
    return output


def render_figure(data):
    rows = matrix(data)
    groups = [
        ('Backbone', '01    HR-VILAGE backbone'),
        ('External', '02    Other cohorts and related analyses'),
    ]
    width, left, right, top, line = 1512, 430, 46, 276, 34
    col = (width - left - right) / len(COLUMNS)
    height = top + len(rows) * line + len(groups) * 41 + 180
    parts = []
    add = parts.append
    add(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-labelledby="f-title f-description">'
    )
    add('<title id="f-title">POLIS Figure 1. Host measurements and access by study record</title>')
    add(
        '<desc id="f-description">Assay coverage for records with a mapped modality, grouped by source. '
        'Several rows may point to the same release. The catalog supplies a text alternative with source links.</desc>'
    )
    add(
        '<style>text{font-family:Inter,Arial,sans-serif;fill:#192f3c}.serif{font-family:Georgia,serif}'
        '.mono{font-family:Menlo,Consolas,monospace}.faint{fill:#566d77}.bold{font-weight:600}</style>'
    )

    def rect(x, y, w, h, fill, rx=0):
        add(f'<rect x="{x:.2f}" y="{y}" width="{w:.2f}" height="{h}" fill="{fill}" rx="{rx}"/>')

    def text(x, y, value, size=16, css='', anchor='start', attr=''):
        add(
            f'<text x="{x:.2f}" y="{y}" font-size="{size}" class="{css}" text-anchor="{anchor}" {attr}>{escape(str(value))}</text>'
        )

    def mark(x, y, kind):
        color = MARKS[kind][0]
        add(f'<g transform="translate({x:.1f} {y})" fill="{color}">')
        if kind == 'open':
            add('<circle r="7.5"/>')
        elif kind == 'managed':
            add('<rect x="-6.5" y="-6.5" width="13" height="13" transform="rotate(45)"/>')
        elif kind == 'registration':
            add('<rect x="-7" y="-7" width="14" height="14" rx="1.5"/>')
        elif kind == 'request':
            add(
                f'<rect x="-6" y="-6" width="12" height="12" fill="none" stroke="{color}" stroke-width="3" rx="2"/>'
            )
        elif kind == 'derived':
            add('<path d="M0 -9 L9 7 H-9 Z"/>')
        elif kind == 'check':
            add(f'<circle r="7" stroke="{color}" stroke-width="2.5" fill="none"/>')
            add('<circle r="2.5"/>')
        else:
            add('<circle r="3.9"/>')
        add('</g>')

    rect(0, 0, width, height, '#fdfdf9')
    rect(46, 35, 39, 5, '#067867')
    text(98, 43, 'POLIS    /    FIGURE  01', 15, 'mono bold')
    text(
        width - right,
        43,
        data['snapshot']['reviewed_utc'] + '   •   STUDY METADATA',
        14,
        'mono faint',
        'end',
    )
    text(46, 103, 'Host measurements and data access', 47, 'serif')
    text(
        47,
        140,
        'Each row is a catalog record. Symbols indicate evidence for an assay and the best identified route to its data.',
        19,
        'faint',
    )
    for i, (k, (_, title)) in enumerate(MARKS.items()):
        x = [56, 239, 449, 623, 823, 1000, 1235][i]
        mark(x, 181, k)
        text(x + 19, 187, title, 16)
    rect(46, 207, width - right - 46, 1, '#c3d0ce')
    text(55, 255, 'ID', 13, 'bold faint')
    text(122, 255, 'STUDY OR ANALYSIS', 13, 'bold faint')
    text(409, 255, 'TYPE', 13, 'bold faint', 'end')
    for j, (label, _) in enumerate(COLUMNS):
        x = left + col * (j + 0.5)
        chunks = {
            'Bulk RNA': ['Bulk', 'RNA'],
            'Other RNA': ['Other', 'RNA'],
            'Small RNA': ['Small', 'RNA'],
            'DNA methyl.': ['DNA', 'methyl.'],
        }.get(label, [label])
        for h, word in enumerate(chunks):
            text(
                x,
                256 - (len(chunks) - h - 1) * 17,
                word,
                12.0 if len(word) > 10 else 13.2,
                'bold',
                'middle',
            )
    y = top
    for key, label in groups:
        subset = [(r, c) for r, c in rows if r['layer'] == key]
        rect(46, y, width - right - 46, 33, '#e0eee9', 4)
        text(56, y + 22, label, 15.5, 'bold')
        text(width - right - 12, y + 22, f'{len(subset)} records', 13.5, 'mono faint', 'end')
        y += 35
        for i, (r, cells) in enumerate(subset):
            pid = r['polis_id']
            if i % 2:
                rect(46, y, width - right - 46, line, '#f2f5f2')
            text(55, y + 22, pid, 14, 'mono faint')
            label = {
                'P011': 'BioVacSafe',
                'P012': 'Imperial combined',
                'P013': 'FLU010 · Barinthus',
                'P016': 'NIH · Walters',
                'P023': 'Oropharyngeal study',
                'P025': 'FluPRINT · adults',
                'P077': 'NIH digital follow-up',
                'P088': 'Pittsburgh · PMBC',
                'P090': 'Pittsburgh · immune reports',
                'P093': 'Hayden · cytokines',
                'P094': 'Fritz · nasal cytokines',
            }.get(pid, r['name'])
            text(122, y + 22, label, 15.5)
            subtype = ' / '.join(r['subtype'])
            text(409, y + 22, '—' if subtype == 'Unresolved' else subtype, 13, 'mono faint', 'end')
            for j, cell in enumerate(cells):
                x = left + col * (j + 0.5)
                if j in (0, 5, 7, 9, 11):
                    rect(left + col * j, y, 1, line, '#dce5e2')
                if cell:
                    title = ', '.join(MARKS[m][1] for m in cell)
                    add(f'<g><title>{escape(pid+" · "+COLUMNS[j][0]+" · "+title)}</title>')
                    for n, kind in enumerate(cell):
                        mark(x + 20 * (n - (len(cell) - 1) / 2), y + 16, kind)
                    add('</g>')
            y += line
        y += 6
    rect(46, y + 9, width - right - 46, 1, '#b0c6bf')
    text(46, y + 44, 'Reading the matrix', 19, 'bold')
    text(
        46,
        y + 72,
        'The same dataset can appear on multiple rows. The two bulk RNA symbols for P012 refer to open nasal counts and managed blood data.',
        16,
        'faint',
    )
    text(
        46,
        y + 97,
        'Small RNA and protein studies need cohort confirmation. “Other RNA” includes targeted and planned expression assays. Blank cells indicate no mapped evidence.',
        16,
        'faint',
    )
    text(
        46,
        y + 122,
        'Selected records have at least one listed modality. The matrix omits clinical-only studies, comparators, pipeline and watch records. Access does not establish eligibility.',
        16,
        'faint',
    )
    text(
        46,
        y + 155,
        'SOURCE    POLIS   /   studies.csv   +   releases.csv   +   requests.csv',
        13,
        'mono faint',
    )
    text(width - right, y + 155, 'Pooled Omics of Longitudinal Immune Studies', 14, 'faint', 'end')
    add('</svg>')
    return '\n'.join(parts) + '\n'
