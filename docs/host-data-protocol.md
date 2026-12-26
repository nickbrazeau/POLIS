# Local collation of public human host measurements

**Technical plan, 26 December 2026** · [Evidence map](../README.md) · [Source selection](open-data-plan.md) · [Public sample-sheet rules](../data/review/sample_sheets.csv)

This companion to the review checks whether existing public human expression measurements can be organized by sample and nominal visit. It is a retrospective engineering exercise. File exploration and an earlier unfinished draft preceded this plan. It does not test an effect, link people across studies, infer clinical risk or provide experimental instructions.

The [additional vaccine file](host-extension.md) applies separate sample and visit rules to nine further public releases. Its records and totals are outside the first collation below.

## Inputs and scope

Start with the 14 source series for which POLIS already has aggregate visit counts. Use only public host expression matrices, sample annotations, platform annotations and a versioned human gene lookup. Use the listed influenza subset of a mixed release and keep assigned vaccination distinct from infection. Preserve study, series, specimen, cell fraction and assay context. A listed series, a gene matrix and an eligible study are three distinct units. Keep technical checks separate from eligibility and from a decision about the rights to reuse data.

Treat the [NCBI molecular data policy](https://www.ncbi.nlm.nih.gov/home/about/policies/#data) and [EMBL-EBI terms](https://www.ebi.ac.uk/about/terms-of-use/) as repository-level evidence. Both leave third-party rights with the source owners. Cite the source records, record a checksum and byte length for each file, and keep the local build separate from publication. Exclude controlled or restricted files, personal attributes, biological sequences and private lab systems. Publish only code, source provenance and aggregates. No permission for redistribution of any participant data is assumed.

## Selection and quality checks

1. Read the submitted sample annotations and match the [saved totals](../data/review/sample_sheets.csv). Require an explicit one-to-one match between sample identifiers and expression columns. Refuse positional joins, ambiguous identifiers or inferred matches across deposits. Retain an unresolved series in the audit with its reason.
2. Keep labels scoped to their own accession and any necessary cohort subdivision. A label may describe a study episode. Preserve the original visit, nominal time and reference event. Convert explicit hours or days to a common unit without rounding, interpolation or aligning unlike reference events. Count one distinct visit per label and time, regardless of replicate or fraction count.
3. Record unlinked, out-of-scope and empty columns. Keep technically usable observations for labels with repeated visits, flag replicate rows, missing or changing group labels, uncertain assignment and possible overlaps. Keep each tissue separate. Report a conservative subset requiring a reference and two distinct later visits, an unambiguous label and no known group conflicts. Distinguish study-level availability from individual-level completeness.
4. Map human features using explicit gene identifiers or unique human matches from a dated annotation. Retain only unambiguous feature-to-gene mappings. Report mapping loss and multiplicity. Summarize multiple normalized probes per gene by the sample median. Keep counts and processed measurements separate, preserve their reported scales and mark missing entries. Never silently replace a missing value by zero.
5. Deliver a common sample index and gene axis with readable source-specific values. Report dimensions, shared feature coverage, exclusions and unresolved cases. Never add the label denominators to report distinct people. Do not fit a pooled model, infer cross-study comparability or substitute another study’s measurements. A sensitivity subset is a technical filter and cannot establish permission, attribution or biological comparability.

The [release ledger](../data/releases.csv) and [overlap register](../data/overlaps.csv) remain the starting points for assessment of other modalities and controlled resources.

## Result of the first build

The [23 source files](../data/review/history/2026-12-26.3/host/files.csv) were collected on 25 December 2026 and checked on 26 December. Each entry gives an HTTPS source, byte length and SHA-256. The [series audit](../data/review/history/2026-12-26.3/host/series.csv) partitions 5,717 submitted rows. The [sample-sheet rules](../data/review/sample_sheets.csv) select 4,468. The remaining 1,249 are outside the selected subsets. In order, the technical checks remove 153 rows without reliable links, two empty columns, 16 rows with missing or inconsistent groups and 22 rows without repeat visits in the same specimen and fraction.

**4,275 sample rows from 13 series** passed. They represent 4,162 combinations of series, local label and visit. Thirteen rows are additional replicates within a specimen and visit. Separate fractions also share visits. The stricter reference-plus-two filter retains 4,101 rows. It rejects any label with a replicate in that specimen, even if the other visits are complete. A label count in the CSV applies only to its source. No cross-series participant count is available.

- The [E-MTAB-13041 deposit](https://www.ebi.ac.uk/biostudies/arrayexpress/studies/E-MTAB-13041) lists 146 columns and 146 samples. No column matches a source, extract or assay name. The deposit lists no separate correspondence file. All 146 remain unlinked.
- [GSE217770](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE217770) uses leading zeros inconsistently. After normalizing the numeric label, one visit in the sample sheet has no exact column and one column has no matching visit. Both involve the same label. All seven visits of that label are held out.
- [GSE61754](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE61754) has two entirely missing columns. [GSE253685](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE253685) has missing groups, and [GSE253686](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE253686) has inconsistent groups. No value was imputed.
- The shared series [GSE118223](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE118223) has two candidate parents. The private field `catalog_links` preserves both. A per-sample parent is unresolved. [GSE175551](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE175551) requires a repeated label within the same compartment and cell fraction. [GSE230494](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE230494) has only two nominal visits.

### Corrected report links

The first local build used the original shortlist, which lacked the later catalog groups for two vaccine reports. The builder now takes its links from the [reviewed reading list](../catalog/shortlist.csv). The rebuilt file adds P0101 to 384 rows in GSE102012 and P0102 to 301 in GSE217770. A separate cell-by-cell comparison found identical values, missingness, gene and sample order, source correspondence and remaining annotations. Neither group code links a person across releases.

### What the gene axis means

The local matrix has [38,227 genes](../data/review/history/2026-12-26.3/host/coverage.json). Of these, 6,928 have at least one observed value in every linked series. That does not imply complete measurements in every sample. The number of mapped source features precedes array-probe collapse. The 28 mapped gene rows with no observed values in their series are excluded from measured coverage. The audit reports other missing entries inside each series separately from unmeasured genes.

The annotation lookup uses human NCBI Gene IDs. [GPL14604](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GPL14604) uses the Entrez Gene custom definition. Three other arrays use the platform's unique Gene ID annotation. For Ensembl IDs, ignore a numeric version suffix only, require a unique NCBI cross-reference, and omit every row if more than one input row maps to the same gene. A symbol is display metadata. The gene lookup at the live source can change. A checksum failure requires a new, documented build or the exact archived input.

## Reproduce locally

The main catalog build has no scientific Python dependency. Its offline check validates the inventory, sample accounting and gene histogram. The optional build used Python 3.13.5 and [these package versions](../requirements-host.txt). The original inputs total about 611 MB. Allow several GB for memory, scratch space and outputs. Check the source terms for the proposed use before downloading.

```sh
python3 scripts/host_data.py --check
python3.13 -m venv .work/host-env
.work/host-env/bin/python -m pip install -r requirements-host.txt
.work/host-env/bin/python -m unittest discover -s tests -p 'test_host_data.py'
.work/host-env/bin/python scripts/host_data.py --fetch --raw .work/host-inputs --out .work/host-build
```

Omit `--fetch` to use already verified files offline. The destination must be new. [The builder](../scripts/host_data.py) verifies every file before parsing, then reopens the written AnnData file and checks all sample keys, columns, values, missing entries, gene names and source masks. The local checksum list is for the exact build. HDF5 byte layout can vary between environments.

| Local output | Interpretation |
| --- | --- |
| POLIS-host.h5ad | Samples by human Gene ID. X contains native values after any within-sample probe median. Missing and unmeasured entries are NaN. The measured matrix in varm distinguishes genes with observations in each source. |
| samples.csv | Observation metadata including series, report PMID, candidate links, pathway, coded label, specimen, visit, nominal hours, reference, replicate and stricter-subset flags. Group codes are local to a series. Baseline alone has no inferred hour. |
| selection.csv | Private flags keyed by `sample_key`. See the [source comparison](../catalog/host-sources.md) for cumulative definitions. |
| confirm-selection.csv | Private flags keyed by `sample_key` for the [narrower comparison](../catalog/confirmation.md). The `confirmed` flag requires the earlier `consistent` flag plus support for study assignment, repeat observations and a direct contribution in both report and deposit for the same pathway. The second flag adds the earlier `complete` rule. |
| host-confirmation.csv | Source-level counts for this additional restriction. A diagnostic reading alone cannot add cases to the original study and deposit set. |
| host-sources.csv, host-appraisals.csv, host-fields.csv, edition.txt | Public evidence tables and the edition of this local build. |
| source_map.csv | Sensitive correspondence between these local keys, source samples and value columns. Keep it with the private build. |
| files.csv, series.csv, coverage.json | The same provenance and aggregate checks available in the public repository. |

Use the [report and source index](../catalog/shortlist.csv) for citations and unresolved overlap. Subset by source, assignment and specimen before interpretation. An observed host measurement carries no inference of individual clinical status or of a common effect across assays.
