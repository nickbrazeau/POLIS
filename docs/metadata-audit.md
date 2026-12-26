# What the public metadata can establish

**22 December 2026 · aggregate checks repeated 23 December · one participant key corrected 25 December** · [Aggregate results](../data/review/metadata_audit.json) · [Methods and parsers](../scripts/audit_metadata.py) · [Worklist](../data/collation.csv) · [Access evidence](../data/review/access.csv)

The checks use public catalog metadata. The script reads only metadata endpoints, compares public labels in memory and writes aggregate diagnostics. It keeps no row-level crosswalk. No assay files, controlled data or participant identifiers are distributed. A study label can be reused, a collection can span studies, and two observations can share a time. The results give no authorization for analysis or sharing.

## Six subsets, three GEO series

The comparison uses GEO sample records from each series and the [pinned HR-VILAGE metadata directory](https://huggingface.co/datasets/xuejun72/HR-VILAGE-3K3M/tree/c68349578b97af04d1102eac5ad9f30f85362c53/meta). Match only a unique GEO key on both sides within the same subset. Set aside absent and repeated keys before comparing the group, source-local label and nominal time. Keep the original hours. For the comparison with fractional days, divide by 24 and allow an absolute rounding tolerance of 0.00000001 day. Baseline and pre-challenge labels are mapped to nominal zero only for the two series described below. These labels cannot establish exact elapsed times.

| GEO series or subset | Expected | Unique matches | Unmatched on either side | Ambiguous keys | Labels | Label–time pairs | Extra rows |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [GSE73072](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE73072) DEE2 | 355 | 355 | 0 | 0 | 17 | 355 | 0 |
| DEE3 | 477 | 477 | 0 | 0 | 24 | 477 | 0 |
| DEE4 | 386 | 386 | 0 | 0 | 19 | 386 | 0 |
| DEE5 | 482 | 482 | 0 | 0 | 21 | 482 | 0 |
| [GSE61754](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE61754) | 88 | 88 | 0 | 0 | 22 | 88 | 0 |
| [GSE90732](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE90732) | 108 | 108 | 0 | 0 | 21 | 105 | 3 |

All 1,896 compared public record keys agree on the selected metadata. This checks consistency between a source and a derivative. Errors in the source can propagate to both.

- In GSE73072, select by both the respiratory group and the study code. The [mixed-series audit](../data/review/pilot.csv) accounts for 1,700 selected rows. The other 1,186 remain outside this comparison. Preserve the negative and nonzero nominal hours in the source.
- In GSE61754 the title carries a local participant code and hours. Check those hours against the structured time label. Do not infer the vaccination group from the code.
- In GSE90732 use the structured subject ID and elapsed hours. Three distinct label–time pairs occur twice. The title includes a replicate indicator. Confirm what it denotes and preserve separate measurements until then.

### Earlier public series

For the [GSE52428](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE52428) check, compare the CEL filename after removing only its own GEO record prefix and the CEL extension, including optional compression. Require a unique candidate in each direction. Reject multiple names and collisions. Of 649 names, 267 point to DEE2 and 380 to DEE3. Two baseline entries are unmatched. There are no ambiguous matches under this parser. The [published duplicate map](https://github.com/XuejunSun98/HR-VILAGE-3K3M/blob/c8d0eb9616f2ad60f30c9882928798a9cd209130/README.md) names DEE4. POLIS retains that discrepancy and uses only DEE2 and DEE3 as supported candidate links.

The older and newer series have different platform identifiers. A file label proves neither byte identity nor comparable preprocessing. The 113 and 268 names in [GSE17156](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE17156) and [GSE30550](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE30550) lack reusable name components. Record this as unavailable evidence. Do not infer disjoint cohorts, uniqueness or permission to discard an entry.

## Six other public series

Each row is a repository record. A complete candidate has both a local code and a nominal day under the stated rule. Repeated pairs count keys that occur more than once. Extra rows count observations after the first for each such key. Neither metric by itself indicates an error.

| Series | Records | Outside title filter | Complete candidates | Labels with day | Distinct pairs | Repeated pairs | Extra rows |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [GSE118223](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE118223) | 414 | 0 | 414 | 83 | 406 | 8 | 8 |
| [GSE253685](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE253685) | 339 | 0 | 339 | 74 | 336 | 3 | 3 |
| [GSE253686](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE253686) | 297 | 0 | 297 | 75 | 295 | 2 | 2 |
| [GSE175551](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE175551) | 135 | 0 | 135 | 12 | 35 | 35 | 100 |
| [GSE299820](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE299820) | 755 | 0 | 0 | 0 | 0 | 0 | 0 |
| [GSE306525](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE306525) | 92 | 72 | 15 | 5 | 15 | 0 | 0 |

**Keep the following uncertainties visible.**

1. GSE118223 has two study prefixes in its titles. Check days against the source day field. Returning participants can contribute distinct episodes. Do not count 83 codes as 83 unique people.
2. The two NOVA series use title codes and structured study dates. Retain rehybridizations in the blood series. Four blood records lack a study group. Three nasal records have a day discrepancy between title and structured field. Three nasal labels have inconsistent group values. These are two different checks. Of 71 shared codes, 68 have a single concordant observed group and three are ambiguous. Three blood codes and four nasal codes occur on only one side. Resolve missingness, conflicts and different visit grids before pairing. Do not impute a group from the other tissue.
3. GSE175551 descriptions contain 12 local codes, but the structured patient field has only seven values. A check on 25 December explained the difference. The patient number restarts in the seven uninfected and five infected people. Number and infection status together match the 12 codes one to one, and each code has one age and one sex. Use the description code. The [paper's paired analysis](https://pubmed.ncbi.nlm.nih.gov/34256007/) also has 12 people. Confirm the assignment against the report, and keep cell fraction and specimen as separate dimensions.
4. GSE299820 has no usable person–day pair in the tested fields. A title token and treatment alone do not supply a visit key. Check the [Dryad companion](https://doi.org/10.5061/dryad.rr4xgxdgt) under its own terms.
5. In GSE306525, 20 titles carry influenza donor codes. Fifteen include an explicit day and five use a descriptive label. A numeric suffix alone does not establish a day. The remaining 72 records are outside the title-based candidate set. This filter does not decide eligibility. Check overlap with the other chromatin release.

## What the release-level checks cover

The [archive snapshot](../data/review/resource_totals.csv) and [checking script](../scripts/audit_resources.py) compare 15 GEO series, four BioStudies records and five ENA projects. The [vaccination additions](vaccination.md#four-documented-records) are GSE52005, GSE74975 and GSE230494. They use the repository's own unit. The GEO check also covers the linked project, platform and publication date. The 23 December check matched all 24 totals and the 11 [linked PMC identifiers](../data/review/report_aliases.csv). These checks apply to selected fields. An umbrella project can contain other experiments, and an archive sample count can exceed the number of participants.

Across all 56 resources the [access ledger](../data/review/access.csv) records 54 metadata checks, one report check and one earlier listing carried forward. The COVID19-CellAtlas reference comes from a paper. A portal alone does not identify the deposit. The FlowRepository listing FR-FCM-Z2NZ could not be confirmed on 22, 23 or 25 December, because the site did not respond. The [paper](https://pubmed.ncbi.nlm.nih.gov/33044226/) describes 381 profiles. A file inventory and a profile count are different quantities. Keep the worklist item on hold. No analysis or redistribution decision has been made for any resource.

The [report checks](../data/review/report_checks.json) preserve five located population counts and their source-specific definitions, the four DEE groups from [Liu Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC4722633/#Tab1), and the six publication and five registry locations that support the wording flags. The [script](../scripts/audit_reports.py) checks that the two parts of C061 reconcile and that the report refers to the same randomized and challenged population. A wording match identifies a passage for the reviewer. It cannot confirm the eligibility of an arm.

## Repeat the check

Run `python3 scripts/audit_metadata.py --check` in an environment with public internet access. Without `--check`, the script writes aggregate JSON to standard output. Inspect a proposed change in the ignored working directory before updating the saved evidence. `make check` uses only the frozen aggregate results and synthetic fixtures. Keep retrieval dates, version pins, unmatched and ambiguous totals together. A changed source layout, no longer available record or a new discrepancy requires review.

For later authorized work, record the source version, file name, byte size and checksum privately. Preserve the original source codebook, units, timing, visit windows, assay version and definition of each measured outcome. Compare conflicting phenotypes against their respective reports. Resolve a shared measurement before forming development and validation groups. The [permissions ledger](../data/review/access.csv) keeps the observed access route separate from any decision for analysis or redistribution.
