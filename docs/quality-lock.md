# How the verification shortlist was locked

**28 December 2026 · Edition 2026-12-28.1** · [Dashboard](../catalog/quality-lock.html) · [Shortlist](../catalog/quality-lock.md) · [All decisions](../catalog/quality-lock.csv) · [Aggregate checks](../catalog/quality-summary.json) · [Lock manifest](../data/review/history/2026-12-28.1/quality/freeze.json)

## Decision

The strict high-quality set contains only outcomes graded low risk overall. That set is empty. The [aggregate record](../catalog/quality-summary.json) lists it under `low_risk_items`. The separate `members` list identifies the three results to verify first. One shortlisted result has a verifiable local RNA series. Neither the shortlist nor the presence of a file establishes eligibility for a pooled analysis, a vaccine comparison, a clinical prediction or unrestricted reuse.

This is a retrospective review of the existing POLIS collection. The main literature search closed on 26 December 2026. The 27 December outcome review covered one result from each of 31 reports, comprising 25 reports in the requested selections and six boundary or supplemental checks. Several refer to the same people. The [19-series collection](host-collection.md) includes other studies, including vaccination-only series, that were outside this outcome appraisal. No unassessed series receives a grade by association.

## How decisions were made

1. Replay the [local protocol](bias-protocol.md) on the final adjudication for each result. Compare all 186 [domain judgments](../catalog/bias-domains.csv), 330 [question responses](../catalog/bias-items.csv) and 31 [group decisions](../catalog/result-groups.csv). The original reviewers and adjudicators were AI agents. This update adds a file-level reconciliation. The historical ratings still await human verification.
2. Retain the original verification priorities. A result must have direct or paired longitudinal evidence, a supported repeat count, article evidence, an identified group (including documented reuse), low original concerns for period and missing observations, and low risk or some concerns overall. Never sum checklist answers or rank by sample size. Other eligible outcomes with some concerns or indeterminate risk stay on hold. High risk is set aside. An outcome outside the target interval is excluded from consideration.
3. Check the measurement and population against local files separately. The selected result itself must match the people, assay and visits. A related RNA file for another assay, another arm or the study's discovery group is insufficient. Keep repeat contributors distinct from complete cases and from samples. A blank repeat count is unknown. Do not sum participant counts across studies.
4. Preserve the [original reporting shortlist](../catalog/controlled-quality.md) separately. That assessment established participant accounting for Muller, Park and Shetty. It did not establish low risk of bias or availability of quantitative viral measurements.

The [frozen decisions](../data/review/history/2026-12-28.1/quality/decisions.csv) record the specific reason for each inclusion or exclusion. The assessment fields refer to the original outcome. The new data checks cannot upgrade those grades or transfer them to linked outcomes.

## Source reconciliation

### Davenport 2015 and the reused Duke cohort

[Davenport Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC4281383/#Tab1) reports the external validation result in [Huang’s 17-person series](https://pmc.ncbi.nlm.nih.gov/articles/PMC3161909/). The Oxford derivation group has 22 people and does not enter this count. The article describes two reference samples and four later samples per participant. We read the electronic table and the printed table independently. They agree in every cell. There are **101 classifications out of 102 planned**, with a dash at one first baseline. All 17 contribute at least five observations, and 16 have all six. The initial missing-data assessment relied on the prose and assumed all six were observed. The linked records contradict that assumption. The archived vote remains visible and requires reassessment. No outcome grade was changed.

We matched the six labels to [GSE30550](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE30550), using the original person and visit keys and the [existing array checks](linkage.md#from-the-published-table-to-the-expression-index). All 101 observed cells have matching local arrays. The missing reference is absent from the deposit at the same person and visit. We checked the coverage of the classifications without reproducing the classifier or estimating its performance.

Across the wider 16-visit grid, 267 of 268 submitted arrays in GSE30550 have identical array files in the combined release. [GSE52428](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE52428) maps to that same set of 267. Thirteen people have 16 matched profiles, three have 15 and one has 14. The unmatched array lies outside the six-visit window. This corroborates repetition in the archive but does not prove the exact set of profiles in the original analysis. The broader DEE2 group contributes 355 of the 1,700 retained [GSE73072](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE73072) samples. Count this cohort once across releases and reports.

### Gentile 1999 and Lillie 2012

- [Gentile](https://pubmed.ncbi.nlm.nih.gov/10359884/) reported an IL-10 outcome in 11 allergic and 14 nonallergic participants. We rechecked the archived abstract and publisher reading notes. The publisher PDF was unavailable for this recheck. The notes describe five blood draws per person but do not document all assay failures. No matching participant-level IL-10 file was established here.
- [Lillie](https://pmc.ncbi.nlm.nih.gov/articles/PMC3369564/) described repeated T-cell measurements for 11 main-study vaccine recipients. The article supports a pre-challenge reference and eight later occasions. A complete paired dataset at every occasion remains unverified. Exclude controls, pilot recipients and other selected subgroups from this denominator. [GSE61754](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE61754) contains related Oxford RNA data. Those measurements cannot stand in for the selected T-cell outcome. The separate high-risk Lillie symptom result concerns controls.

### Clinical overlap

Reconcile the original sample order and count distinct clinical visits once. The 702 RNA rows linked by day or schedule include 550 Walters rows across 296 visits and 152 Duke rows across 152 observations, including 34 reference visits. A further 270 link only to the participant. An unresolved link never indicates a negative test.

For Duke, restrict the existing study schedule to the 101 matched validation rows without choosing new nearest visits. Of these rows, 33 are references, 34 have a scheduled follow-up pair and the remaining 34 have no pair. Of the 34 follow-up pairs, 20 carry upper bounds and 14 have numeric values. Eight of the 14 have units printed in the [companion report](https://pmc.ncbi.nlm.nih.gov/articles/PMC5126380/#T1), and six of those have matching reported hours. Only one of the five people with such an hour match has more than one. In the broader DEE2 cohort, three of six people have repeats at matching hours. The selected companion specimens are a subset. The available evidence cannot establish simultaneous collection. Keep the [two longer codes and one conflicting day](linkage.md#duke-titer-units-and-collection-times) unresolved.

The [Walters qPCR series](linkage.md#walters-qpcr-scale-and-zeros) has unresolved zeros and uncertain tested visits. Its scale is distinct from the Duke infectious titer. The selected 2025 serum-protein appraisal does not grade the RNA–qPCR pairing. The [FLU010 comparison](linkage.md#flu010) concerns placebo participants. The [Gambian vaccine series](linkage.md#separate-vaccine-follow-up) links only baseline RNA to later vaccine shedding and sits outside the collection.

## Reproduction and change control

The [public check](../scripts/quality_lock.py) verifies the lock digest, all review rows, supporting table hashes, membership, decisions, cohort scope and nested counts without private files. Run `python scripts/build.py --check` and `python scripts/verify_manifest.py`. The lock covers the last local edition, the three frozen inputs, the two prior review archives and the contributing published tables. The host table is sorted by accession for the lock. Four fields change with live reviews and are checked separately by the collection build (`paired_support`, `six_domains` and the two phase checks). The remaining fields, including sample counts and study IDs, stay fixed. Checksums detect changes. They confer no rights or approval.

A private replay also needs the original owner-only directories, the 27 December review packets, the original article XML, the two printed articles named in the [receipts](../data/review/history/2026-12-28.1/quality/receipts.json), the host environment and `pdftotext`. The article files must be named `J047.pdf` and `J032.pdf`. The command verifies the existing files without fetching replacements or writing individual data.

```sh
python scripts/quality_replay.py \
  --host .work/deliverables/POLIS-collection-2026-12-26 \
  --first .work/deliverables/POLIS-reviewed-2026-12-26 \
  --original .work/linkage-2026-12-27/inputs \
  --linkage .work/deliverables/POLIS-linkage-2026-12-27.7 \
  --papers .work/linkage-2026-12-27/sources \
  --packets .work/bias-2026-12-27 \
  --printed .work/quality-2026-12-28/receipts
```

Keep the archived release and ballot files unchanged. A different group, outcome, judgment, new author information or change to the linked data requires a new version, a documented difference and repeat checks. The [compact dashboard](../catalog/quality-lock.html) is a self-contained snapshot. Expand a report to see its reason and next check. Switch the Duke display among pairs, people and people with repeated observations. Each view scales both windows to the largest value for that measure. The original six domain grades remain in the decisions table. The `missing_review` field flags any reopened judgment. Dashboard choices leave the roster unchanged.
