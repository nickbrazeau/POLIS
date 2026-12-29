# One local index for the public human host measurements

**26 December 2026** · [Source register](../catalog/host-inventory.csv) · [First collation](host-data-protocol.md) · [Vaccine supplement](host-extension.md) · [Phase review](../catalog/phase-review.md) · [Coverage by series](../catalog/host-collection.csv) · [Totals](../catalog/host-coverage.json)

## Transcriptomic quality

The [RNA dashboard](../catalog/rna-quality.html) reviews all 19 series. Sixteen pass the matrix checks and eight also meet the longitudinal rule. The private sample indexes preserve the original matrix and its older coverage fields. Read the [methods](rna-quality.md) and [cohort decisions](../catalog/rna-quality.csv) before selecting profiles.

## Ancillary viral-load reporting

The observation table has no numeric viral-load field. The [separate clinical linkage](linkage.md) covers every sample key. For Walters, 550 of 617 RNA observations match 296 clinical participant-days. The 541 [strict RNA matches](../catalog/walters-days.csv) cover those same visits. For 17 people in Duke DEE2, 355 RNA observations link to daily titer series. Of 118 scheduled follow-up pairs, 33 have a reported amount and 85 an upper limit. No common collection time was verified. FLU010 has no verified clinical key. The linked baseline vaccine resource is outside this collection. [Search the evidence](../catalog/linkage.html) · [Controlled source audit](../catalog/viral-load.md)

## What the collection contains

The local `POLIS.h5ad` file stores **5,541 sample rows from 19 series** under a common index of 38,227 human Gene IDs. It includes 4,275 rows in the first collation and 1,266 in the additional vaccine file. It aligns identifiers and retains the native measurements. Counts, processed array signals, normalized values, tissues and study time origins differ. Direct comparison of their values requires a separate scientific assessment.

| Original source grouping | Series | Sample rows | What the rows establish |
| --- | --- | --- | --- |
| Controlled infection and sequential studies in the first file | 8 | 3,179 | Samples assigned to this technical source group, including earlier visits. Some group and phase assignments are unresolved. |
| Vaccination in the first file | 5 | 1,096 | Samples from the five vaccine series. |
| Additional vaccination | 6 | 1,266 | Technical matches to individual expression columns. No paired report assessment at sample level. |

The rows can include repeat visits, more than one specimen per visit, technical replicates, samples before an event, and people who also contributed to another source. They provide no denominator of unique participants. Keep the [unresolved sources](../catalog/host-inventory.csv) in view, including held files and releases without the required visit keys. This is an expression collection. It cannot establish coverage of other assays or of all eligible studies.

### Where measurements are missing

Of 211,815,807 cells, 94,183,635 contain measurements. There are 2,892,888 missing values for genes present in a series and 114,739,284 positions for genes outside the series. A zero is a recorded value. The [source table](../catalog/host-collection.csv) gives all three counts separately. A blank under `paired_support` or `six_domains` means that no sample comparison was made. A zero means the comparison was made and no rows qualified.

The [technical record](../data/review/history/2026-12-26.23/collection/coverage.json) preserves the number of genes at each coverage level. For example, `13+6` in `genes_by_component_counts` means the gene occurs in every series in each file. The [current summary](../catalog/host-coverage.json) recalculates evidence totals when decisions change. The shared gene IDs provide a common index. They carry no guarantee of compatible assay measurements.

## Reproduce privately

Use the [pinned Python environment](../requirements-host.txt) and the two original build protocols. Use a private directory that does not already contain a result for each output. From the repository root, with the environment active and both source caches in place, run the following commands. Replace the two input paths with the location of the respective public-source cache when necessary.

```sh
umask 077
python scripts/host_data.py --raw .work/pool/raw --out .work/build-first
python scripts/host_extension.py --raw .work/extension-raw --out .work/build-supplement
python scripts/host_collection.py --first .work/build-first --supplement .work/build-supplement --out .work/collection
python scripts/host_collection.py --verify --first .work/build-first --supplement .work/build-supplement --out .work/collection
```

The first two builders can retrieve missing public inputs with `--fetch`. Each requires pinned digests. A source change requires review. The collection commands use no network access. Run `--verify` for an existing directory. It reads both source builds, checks the complete manifests against the digests stored at assembly, and verifies the outputs without rewriting them. On POSIX systems, use owner-only directories and files. A changed source build requires a new output directory. Allow space for the originals, the two component builds, a temporary matrix of about 1.7 GB and the compressed collection. Keep the component builds. Their private source maps retain the original identifiers for verification. The combined directory omits those maps. No private dashboard, controlled file or original identifier crosswalk is in the Git repository.

Verify the aggregate counts without the scientific dependencies or local sources with `python3 scripts/host_collection.py --check`. The public checks reconcile the joint coverage distribution against both component distributions, the sum of source gene counts, sample counts, missingness, comparison status and phase decisions. The visit counts without numeric times reconcile internally. Verification of those times and the gene identities requires the private files. A local comparison with both components establishes preservation during assembly. To check the original assignments, repeat the component builds from the source caches. Public aggregates and source hashes cannot independently establish the contents of a local file.

## Inspect the file

| Location | Interpretation |
| --- | --- |
| `obs_names` and `samples.csv` | The existing scoped sample key in the same order as the matrix. Keep `accession`, `label_key`, `group_code`, `specimen`, `visit` and `replicate` together. A key identifies an observation within one source. |
| `catalog_links`, `report_pmid`, `exposure_group` | Earlier POLIS addresses, the named report where one was established, and the source grouping used for this descriptive count. More than one plausible assignment can be retained. A link cannot establish which study arm supplied an observation. |
| `nominal_hours`, `reference_event`, `reference_visit` | Use the submitted visit label together with its reference event. The 271 rows without an interpretable numeric time retain a missing value. No rounding, interpolation or cross-study time matching occurs. |
| `source_file`, `strict`, `assay_units` | Which technical build supplied the record, whether it meets that build’s visit rule, and the original measurement scale. Visit rules differ across the two builds. |
| `deposit_review`, `named_report_review`, `evidence_link` | Later source-level eligibility and comparison status. A series-level label applies to every row in that series. For example, only 116 of the 119 rows in E-MTAB-13038 meet the sample-level paired criterion. |
| `paired_support`, `six_domains` | Sample-level results from the [source check](../catalog/host-sources.md) and [subsequent confirmation](../catalog/confirmation.md). Of the first 4,275 rows, 417 meet the paired criterion and none meet all six domains. The additional 1,266 have `not assessed` in both fields. |
| `deposit_phase_check`, `report_phase_check` | Whether the corresponding record passes the conservative controlled infection review. `not assessed` means outside the main phase review, including the vaccine-only comparison. These are judgments on whole records and cannot establish the phase of an individual sample. |
| `analysis_permission`, `redistribution_permission` | Status from the public source inventory. Access and permission are separate. Verify each intended use with the original terms. |
| `var_names` and `var.symbol` | Numeric human Gene IDs represented as strings and the original common annotation. Symbols are labels. The join uses Gene ID. |
| `X`, `varm['measured']` | A source has measurements for a gene when its flag is true. This applies to 6,730 genes across all 19 series. A false flag means no value in that series. An unobserved cell stays missing even where the flag is true. An observed zero remains zero. |
| `uns`, `provenance.json`, `coverage.json`, `sources.csv`, `SHA256SUMS` | Local file hashes, public source-manifest hashes, catalog edition, technical totals, access cautions, and the checksums of every other file in the directory. |

The [collector](../scripts/host_collection.py) rejects different editions, extra files, changed checksums, duplicate series or sample keys, contradictory gene symbols, inconsistent sample order or review flags, and mismatched row or feature counts. It reopens the output and compares every cell with its source, including structural absence. The same host data can have different binary file hashes after a rebuild. Use the recorded digests to verify one build and compare measurements, keys, missingness and annotations for semantic equality across builds.

The first file contributes 116 controlled-group rows and 301 vaccine rows to paired support. In both series the deposit review also used the linked report. No paired row passes both source-level [infection checks](../catalog/phase-review.md). For E-MTAB-13038, the deposit has an ambiguous registration and its paper has more than one POLIS ID. The other 301 rows concern vaccination alone, outside that comparison. None of the 4,275 assessed rows passes all six appraisal domains. The additional 1,266 rows lack this assessment. Analysis and redistribution remain undetermined for all 19 series. Keep all local artifacts private.
