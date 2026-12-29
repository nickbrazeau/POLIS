# Transcriptomic quality in the retained host collection

**28 December 2026 · 2026-12-28.2** · [Dashboard](../catalog/rna-quality.html) · [Shortlist](../catalog/rna-quality.md) · [By series](../catalog/rna-series.csv) · [By group](../catalog/rna-quality.csv) · [Evidence lock](../data/review/history/2026-12-28.2/rna/freeze.json)

## Decision

Start with the **16 series that pass the matrix checks** for questions about the available expression measurements. For questions requiring a reference and two later observations, **eight series** also pass the longitudinal screen. This gives 11 comparison groups, 406 qualifying records and 3,168 selected profiles. The 19 series were already retained by the [collection review](host-collection.md). Excluded, unlinked and unavailable files remain outside this denominator.

A matrix pass concerns observed values, mapping, profile integrity and unusual samples. Longitudinal priority adds coverage and timing. Both are retrospective technical judgments made by AI. Neither establishes low risk of bias, human approval, clinical validity, adequate power, raw laboratory quality or permission to analyze or redistribute the data. The [earlier assessment](quality-lock.md) answers a different question about reported outcomes. Neither that assessment nor viral-load availability enters the rules.

### Where to start

- **Controlled exposure, peripheral blood.** Duke GSE73072 contributes 81 qualifying local records in four separately assessed cohorts. All 81 retain a reference and two later observations. Only 32 have no warning anywhere in the retained history. Dense sampling gives each record more opportunities to trigger warnings. Keep the cohorts and their time axes distinct.
- **Prior vaccination and comparison groups.** Oxford GSE61754 contributes 22 records. Each has an explicit reference without a numeric hour. Twenty retain the same two later times. Keep the two groups distinct in any later comparison.
- **Nasal sequencing.** Imperial E-MTAB-13038 supplies normalized counts for 17 qualifying records out of 18. Its parent study remains unresolved. It passes at 90% and falls below 95%. Do not use a raw-count model on this normalized table.
- **Vaccination.** GSE107990 contributes the most qualifying records but lacks a stable treatment-arm field. GSE102012 and GSE217770 retain multiple source groups. GSE120717 and GSE120718 share a report. Their phases and earlier screening visits require separate treatment. The [series table](../catalog/rna-series.csv) gives the caution for each release.
- **Other uses.** GSE230494 and three GSE223316 schedules permit a single follow-up. GSE211368 has coded visits with no authorized time translation. GSE90732 has unresolved duplicate occasions. These design and identity issues limit the longitudinal subset even where the profiles pass.

## Scope and reconstruction

The review used existing processed human expression measurements. The first component contributes 4,275 rows from 13 series and the second contributes 1,266 rows from six. The primary data, source crosswalks, derived sample indexes and individual diagnostics stay private.

1. Verify the [first](../data/review/history/2026-12-26.3/host/files.csv) and [supplement](../data/review/history/2026-12-26.16/host-extension/files.csv) manifests and their 23 and 14 input entries, including shared annotation material. Rebuild both sets of sample annotations, column assignments, mapped measurements, coverage and missingness. Check the component matrices and the combined file with the software for its original edition, 2026-12-26.28. See the [component receipts](../data/review/history/2026-12-28.2/rna/inputs.json).
2. Recheck the collection manifest, sample order, dimensions, assay-specific validity and membership of each gene in its source panel. All 211,815,807 positions in the 5,541 × 38,227 matrix were checked. There are 97,076,523 within-panel cells, including 2,892,888 missing entries. Absence of a gene from a panel is structural. A recorded zero is observed. Nothing is imputed.
3. Compare like profiles within 28 groups. Split GSE73072 by DEE cohort, GSE175551 by blood or lavage and CD4 or CD8 fraction, and GSE223316 by four incompatible schedules. Keep group codes fixed within each local label. Each sample appears in one group. The 974 distinct accession-scoped labels yield 1,010 group-specific records because the same labels appear in several fractions. These totals do not count unique people.
4. Preserve native assay units. The [original collation](host-data-protocol.md) and [extension](host-extension.md) describe gene identifiers, exclusion of ambiguous mappings and probe medians. Mapping yield and panel size depend on platform design. No common expression scale is assumed.
5. Compare the archived measurements to the [initial working plan and changes](../data/review/history/2026-12-28.2/rna/design.json). The plan followed inspection of existing manifests and earlier aggregate summaries. It preceded computation of the new distribution and similarity diagnostics. The exceptions for known ratio anchors and additional descriptive measures were recorded after inspection. No numeric gate changed.

## Source-reported processing

The [processing notes](../data/review/history/2026-12-28.2/rna-source/processing.csv) summarize the deposited preparation descriptions. The [separate metadata check](../data/review/history/2026-12-28.2/rna-source/audit.json) inspected GEO sample characteristics and the E-MTAB-13038 sample header for named batch and RNA integrity fields. None exposed a field named RIN or RNA integrity. This finding applies only to those fields. A methods paragraph mentioning integrity or read QC cannot establish the result for each retained sample.

- [Duke](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE73072) describes empirical Bayes batch adjustment. The distribution screen therefore examines already adjusted profiles. [Oxford](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE61754) reports two outlier exclusions and low-signal probe filtering. Two empty columns were removed at collation. The new review starts with the 86 retained profiles.
- [GSE107990](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE107990) reports an integrity assessment and exposes an array batch field. The audit matched all 671 profiles to 11 distinct submitted batch labels. Of 172 records, 166 stay in one batch, two cross two batches and four cross three. Keeping the original denominator and withholding all six multi-batch records leaves 158/172 qualifying, 153/172 with shared visits and 621 selected samples. Both coverage thresholds still hold. This sensitivity test does not remove residual between-batch effects or change the locked selection.
- [GSE217770](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE217770) describes read QC. Its transformed expression table does not include the underlying quality reports. The [Imperial annotation](https://www.ebi.ac.uk/biostudies/arrayexpress/studies/E-MTAB-13038) describes size-factor normalization. The other priority arrays report log₂ RMA processing and median polish.

## Matrix screen

An unexpected empty profile, an infinity, invalid count data or a mismatch to the verified input stops replay. On these inputs no such failure occurred. Within the measured panel check for constant profiles and exact duplicates, including the mask and missing pattern. Use the full recorded vector for identity. Near-duplicates or swaps cannot be ruled out by this check.

A profile gets a warning for any unexpected constant value across the panel, an exact duplicate, more than 5% missing measured values, or an extreme within-group diagnostic. Warnings overlap. The profile distribution screen uses the following conventions.

| Input | Level | Spread | Rank comparison |
| --- | --- | --- | --- |
| Processed array, log FPKM or log CPM | Median | Natural log of the interquartile range, floored at 10⁻¹² before taking the log | Submitted mapped values |
| Count-like tables | Log₂ mapped total | Fraction of mapped genes above zero | Values scaled to a mapped total of one million solely for the diagnostic |
| Normalized count table | Fraction above zero | log(1 + IQR) on log(1 + value) | log(1 + value) |

For each variable gene observed in at least 90% of nonconstant profiles in the group, take the coordinate-wise median. For count-like and normalized count tables also require positive expression in at least half the profiles. For each profile compute Spearman correlation with the median vector on jointly observed entries, using average ranks for ties. Require at least 100 comparable genes. The reference includes the observed profile. Absolute correlations are descriptive and should not be ranked across assays.

For each diagnostic center on the group median and divide by the larger of 1.4826 × median absolute deviation and IQR / 1.349. Omit a degenerate diagnostic if its scale is at most 10⁻¹⁰ × max(1, absolute median). Require at least five profiles. Flag absolute level or spread scores above four and similarity scores below −4. Use full precision for the comparison. Count totals refer only to retained mapped genes. They are insufficient to describe read depth, alignment or sequencing error. These are POLIS working rules. They are not a validated cutoff from an external quality standard.

**Matrix pass** requires at least 95% observed cells within the measured panel, no unexpected invalid or identical profiles and at least 90% of retained samples without warnings. All 16 passing series satisfy this in every constituent group. GSE118223 has 1,762,479 missing entries of 7,964,946 measured cells. Inspect probe-level filtering there. Do not infer that the study itself failed.

**Relative data** are reported separately. For GSE253685 and GSE253686, every recorded value at each retained baseline equals one. The [Walters methods](https://pmc.ncbi.nlm.nih.gov/articles/PMC12375958/#S15) document normalization to each participant’s day −1 measurement. The [native probe check](../data/review/history/2026-12-28.2/rna/ratio-check.json) covers 69 PBMC and 71 nasal references, with 5,153,597 observed values before mapping. These 140 profiles are ratio anchors. They do not enter the peer, duplicate or sparse-profile warnings. Subsequent profiles were checked within each release. The two matrices may inform relative change, but baseline expression differences cannot be recovered from these tables.

## Longitudinal screen

Start with every retained label in its own group. Set a record aside if a visit repeats or is marked as a replicate. Use the latest designated reference regardless of its quality flags. An untimed explicit baseline can anchor documented positive follow-up times without assigning a numeric hour. Other references, earlier screening visits and visits without known order do not contribute. Never select a different baseline to avoid a warning. A qualifying record requires an unflagged reference and at least two unflagged, distinct, later nominal times.

Select the two later times shared by the largest number of unambiguous anchored histories **before** considering warnings. Break ties by the earliest ordered pair. Hold this pair fixed after screening. It measures balance within a group. It does not prescribe endpoints, imply identical collection times or align different studies. Shared times are nominal coordinates in each source, not hours elapsed from an imputed baseline.

**Priority** requires the matrix criteria, at least 90% of all retained records qualifying, and at least 80% retaining the reference and common pair. Both cutoffs are inclusive. The two-visit, timing-unclear and relative-only categories flag distinct limitations. There is no minimum cohort size. Sample size matters for later analyses, especially the 11-label phase and the small sorted-cell groups.

### Sensitivity and sources of error

- With only the repeat threshold changed to 80%, 16 groups in 12 series qualify. At 95%, 10 groups in seven series qualify. A series counts once if any group qualifies. Always use the [group decisions](../catalog/rna-quality.csv) for subset membership.
- In the locked groups, 411 of 418 records meet the schedule before warnings. Of these, 406 still qualify and 387 retain the common pair. Only 335 qualify without a single flagged profile anywhere. The 3,420 starting observations include extra references, screening visits, incomplete histories and 127 flagged profiles. The 3,168 selected rows keep the reference and all eligible later observations. The 1,161 rows in the narrower index are three per record.
- A warning can reflect biological variation. In Duke DEE5, seven of 21 profiles at nominal hour 50 triggered a warning. That visit warrants inspection of shared temporal patterns and processing batches before exclusion. Compare results with and without warning-based exclusions. A flagged sample is never deleted from the source.
- The shared gene mask covers 7,222 identifiers in all eight priority series, 9,872 in the three controlled or sequential series and 10,160 in the five vaccination series. A shared identifier does not establish comparable measurement or biological context.
- The retained series cannot establish RNA integrity, sample storage, raw-read or image quality, batch confounding, participant identity across releases or attrition before deposit. Earlier [source comparisons](../catalog/host-collection.csv) help interpret provenance. They are separate from these technical decisions. Neither controlled studies nor vaccination cohorts should be pooled solely on the basis of this screen.

## Reading the tables

The [series table](../catalog/rna-series.csv) counts each accession once. The [group table](../catalog/rna-quality.csv) gives the actual decision unit. Fields repeated from the parent release, such as `sheet_rows`, `retained`, `native_features` and `mapped_features`, must not be added across groups. A blank means unavailable or inapplicable. A zero is a count.

| Fields | Definition |
| --- | --- |
| `matrix`, `tier`, `reason`, `relaxed`, `stricter` | Matrix verdict, longitudinal decision, main limitations and alternative 80% and 95% repeat rules. |
| `stream`, `study`, `stratum`, `specimen`, `reference` | Source scope, possible POLIS IDs, cohort subdivision, specimen and time origin. Several possible IDs do not define a sample-level assignment. |
| `samples`, `trajectories`, `labels` | Retained profiles, group-specific records, accession-local labels. |
| `cells`, `missing`, `zeros`, `genes` | Mapped panel cells, missing within that panel, recorded zeros and genes on that panel. |
| `genes_complete`, `genes_95`, `variable_95`, `comparison_genes` | Fully observed, ≥95% observed, variable among those ≥95% observed, and the separate rank-comparison panel. |
| `corr_p05`, `corr_median`, `missing_p95` | Fifth percentile and median rank correlation, and 95th percentile of within-profile missing fraction. |
| `detected_median`, `mapped_total_median` | Median fraction detected and mapped total where applicable. |
| `invalid`, `duplicate`, `sparse`, `level`, `spread`, `discordant` | Counts for the six potentially overlapping warnings. `flagged` counts the union and `multi_flag` counts profiles with two or more. |
| `anchors`, `ambiguous`, `untimed`, `missing_times`, `replicate_rows` | Records with a reference, records with repeated visits, unambiguous selected references lacking an hour, all rows lacking an hour, and replicate-marked samples. |
| `scheduled`, `ratio_repeats`, `direct`, `paired` | Anchored records with two later visits before warnings, relative histories among them, remaining non-ratio histories, and unflagged reference plus at least one later unflagged visit. |
| `screened`, `timed_screened`, `balanced`, `clean_histories` | Qualifying records, those with numeric reference times, those retaining the shared pair and those with no flags in the entire retained history. These subsets can overlap. |
| `common_before`, `first_h`, `second_h` | Coverage before warnings and pair in nominal hours. |
| `screened_rows`, `common_rows` | Eligible rows within a group and exactly three per balanced record. Include only priority groups in the private indexes. |
| `peak_hour`, `peak_flags`, `peak_samples` | Highest warning fraction at a numeric visit with ten or more profiles, earliest tie. Blank without a qualifying warning. Descriptive only. |
| `extra_references`, `outside`, `flagged_selected` | Other references, rows outside the analysis window and warnings among candidate reference or later samples before exclusions. |
| `previous_strict`, `support_rows`, `measured_groups` | Original coverage flag, historical sample support from deposit and report, and count of nonblank local group codes. Historical support is blank if unassessed. None is a priority gate. |

## Reproduction

The standard public build requires no individual data. It verifies the aggregate archive and input digests, rechecks group denominators against the collection, recomputes all three threshold scenarios and regenerates the dashboard. Run `python3 scripts/build.py --check` and `python3 -m unittest discover -s tests`.

For a local replay use Python 3.13, the [pinned environment](../requirements-host.txt) and the exact original collection identified by the [archive](../data/review/history/2026-12-28.2/rna/freeze.json). Keep these folders private. The earlier component and collection verifiers must be used with their original dated metadata. The new replay checks the exact collection digest and does not relabel it as a later build.

```sh
python3 scripts/rna_profiles.py --collection "$COLLECTION"
python3 scripts/rna_profiles.py --collection "$COLLECTION" --out "$NEW_PRIVATE_FOLDER"
python3 scripts/rna_profiles.py --collection "$COLLECTION" --verify "$NEW_PRIVATE_FOLDER"
```

The first command recomputes group and series diagnostics. The optional outputs are the full private warning table, the selected sample index, the common-visit index, provenance and checksums. Output creation refuses an existing directory. Public verification checks aggregates only. Private replay also compares every row and checksum. A separate numerical check using SciPy rank correlations and an independent SQL reconstruction reproduced the profile warnings and both sample indexes on the original collection. New measurements or revised rules require a separate dated review.

For the optional source audit, the first raw directory must also include the original E-MTAB-13038 IDF metadata file. The script checks its separate hash. Point `SUPPLEMENT_MAP` at the verified vaccine supplement's private `source_map.csv` and `INDEX` at the verified RNA index directory.

```sh
python3 scripts/rna_sources.py --raw "$FIRST_CACHE" --extra "$SUPPLEMENT_CACHE" --source-map "$SUPPLEMENT_MAP" --index "$INDEX"
```

The source audit verifies the deposited metadata fingerprints and processing terms. It attaches the notes after the technical criteria have been set. No batch or integrity field is an inclusion rule.
