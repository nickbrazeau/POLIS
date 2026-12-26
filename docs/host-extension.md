# Additional public host-expression series

**Technical supplement, 26 December 2026** · [Nine series](../catalog/host-extension.md) · [Link evidence](../catalog/host-extension-links.csv) · [First collation](host-data-protocol.md)

## Scope

After the independent [eligibility comparison](../catalog/confirmation.md), nine further GEO deposits were classified as trial-assigned vaccination and had repeated profiles. These are all such supported vaccine GEO records outside the first host source inventory. The list was selected retrospectively. The [technical audit](../scripts/host_extension.py) verifies it against the original comparison. The earlier 13-series file, study and release appraisals, and counts of samples meeting the earlier evidence restrictions stay separate.

The [input manifest](../data/review/history/2026-12-26.16/host-extension/files.csv) covers nine GEO series matrices, two processed gene tables and three annotations. The series files came from the public NCBI download archive on 26 December 2026. The platform and human annotations match the [first build](../data/review/history/2026-12-26.3/host/files.csv). Every file is checked against its recorded length and SHA-256 before parsing. No raw sequencing data, controlled files or private systems are needed.

Use the [GEO terms and disclaimer](https://www.ncbi.nlm.nih.gov/geo/info/disclaimer.html) and the individual releases to assess each intended use. No decision on analysis or redistribution follows from the ability to retrieve or read a file. Keep all input files, source keys and sample-level results private.

## Reading the file

**Six series contribute 1,266 rows.** The [aggregate ledger](../data/review/history/2026-12-26.16/host-extension/series.csv) starts with 1,839 sample annotations. Three series contribute 560 held annotations. Another 13 rows have no second observation under the same series-local label. The 365 retained labels cannot be treated as unique people. The same study may contribute to several deposits.

| Series | Linkage and timing |
| --- | --- |
| [GSE107990](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE107990) | Match GEO sample IDs. Use the submitted subject ID and day. The treatment field distinguishes the reference from later visits. It does not distinguish trial arms. |
| [GSE117580](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE117580) | Match the terminal sample code of each title to one unique count column. Check the group label. Use subject ID and nominal day. The earliest submitted day is the reference. The origin of the submitted time axis is not harmonized with other studies. |
| [GSE120717](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE120717) and [GSE120718](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE120718) | Require agreement among the subject and day in the title, the local description and the stated visit field. Keep earlier screening observations. Day zero is the reference. Keep the two phases separate even when identifiers resemble one another. |
| [GSE211368](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE211368) | Require exact agreement between sample title, description and workbook column. Preserve the stated donor and visit codes, with no inferred day or reference. No row qualifies for the reference-based restriction. |
| [GSE223316](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE223316) | Reconcile subject, cohort and visit identifiers against titles and cohort-specific labels. Treat a baseline as a reference without assigning a numeric hour. Different cohorts can have different reference events. |

Hold [GSE165904](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE165904) because it describes a different type of measurement. The later group reading for [GSE195793](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE195793) was unclear. Do not assume that its shared codes link a person across specimen types. [GSE274606](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE274606) has no explicit person field in the checked annotations. A title suffix alone cannot establish identity.

Every contributing series needs a one-to-one sample-column match, a consistent local group where supplied and at least two distinct observations per retained label. Duplicate times are checked by nominal hour when available. Repeated columns, inconsistent annotations, unrecognized time codes or empty sample columns stop the build. Do not impute missing values, order visits by input position or join people across series.

The `strict` flag requires a reference and two distinct later observations. All rows of a qualifying label receive the flag, including extra and earlier visits. This gives 981 rows under 253 source-specific labels. The flag measures coverage alone. It cannot establish assignment, presence in a published analysis, equivalence of time axes or quality of a study.

## Features and units

The [coverage table](../data/review/history/2026-12-26.16/host-extension/coverage.json) counts 37,055 distinct human Gene IDs and 15,302 present in all six sources. The gene axis indexes observations in different units. Array signals are mapped by the dated platform annotations and multiple unambiguous probes are summarized by their sample median. Counts remain counts. For sequence-derived expression tables, require a unique human identifier and omit all rows of any duplicate gene assignment. Only a numeric version suffix can be removed from an Ensembl identifier. The first collation uses the [same rules](host-data-protocol.md).

The GSE211368 worksheet's declared used range omits data. The reader streams actual rows, checks every header and row width, rejects formulas and error cells and requires the two source row identifiers to agree. Its 100 measurement columns match the annotations and have 17,803 feature rows. Of those, 16,621 have a unique current match and the same Gene ID in the workbook. The remaining 1,182 lack a unique match or corroboration and are excluded. They are included in the native feature total. No symbols are used as substitute keys.

## Reproduction

Use Python 3.13 with the [pinned environment](../requirements-host.txt). The default public build checks the scope, source table and aggregate identities offline. The full local reproduction needs about 441 MB of inputs and additional disk space for the output and scratch data. Use a new output directory. Keep a verified copy of inputs because later versions at the same URLs can differ.

```sh
python3 scripts/host_extension.py --check
python3.13 -m venv .work/host-env
.work/host-env/bin/python -m pip install -r requirements-host.txt
.work/host-env/bin/python -m unittest discover -s tests -p 'test_host*.py'
.work/host-env/bin/python scripts/host_extension.py --fetch --raw .work/extension-inputs --out .work/extension
```

Omit `--fetch` for a local rebuild from the same inputs. If a file changes, record a new version and reassess the mappings before publication. The builder compares the recomputed counts to the frozen aggregates, writes `POLIS-host-extension.h5ad` and reopens it to check the complete observation table, gene IDs, symbols, source masks, values and missing cells.

Join `samples.csv` by `sample_key`. The `source_map.csv` crosswalk is sensitive and must stay local. The report PMID field remains empty because citations and title matches cannot establish a sample-to-report mapping. `catalog_links` identifies a deposit record, and group codes have meaning only within the source. The `measured` mask distinguishes a gene missing throughout a source from a missing cell. Check the local `SHA256SUMS` after copying a build.

The [link ledger](../catalog/host-extension-links.csv) distinguishes citations, retained identifiers, report-level evidence and two additional title leads found by an AI reviewer. A missing accession in the extracted fields cannot establish that the report never mentioned it. A second AI reviewer checked the public accounting and code using synthetic cases. These technical checks do not replace a study-specific review of identity, overlap, attrition, assignment or reuse.
