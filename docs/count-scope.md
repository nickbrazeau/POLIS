# When a participant count can appear in the catalog

**Publication update.** C026 and C027 preserve reported FLU010 counts. Treat them as provisional pending verification of [the correction](https://pubmed.ncbi.nlm.nih.gov/39855249/). The [notice register](../catalog/publication-status.md) records the distinction between a supported original reading and the effect of a later correction. For C045 the [notice](https://pmc.ncbi.nlm.nih.gov/articles/PMC12645972/) concerns affiliation.

**Post hoc export rule · 26 December 2026** · [Original reading instructions](denominator-review.md) · [Record-level audit](../catalog/denominator-checks.md) · [Earlier typed claims](../catalog/population-checks.md)

An independent AI reviewer examined the first export of the population audit at `5596980`. The reviewer found that agreement on a number and a pathway can hide a difference in which people the number describes. The first restriction affects the presentation of those votes. It leaves every reading, eligibility decision and unresolved comparison in the archive.

## Rule

Use `exposed` and `measured` from the [current supported records](../catalog/confirmed-records.csv). A number must meet all the following conditions.

1. The record still qualifies in the [comparison](../catalog/confirmation.md). The count audit found the same assigned pathway. The earlier extraction and later reading agree exactly on the number in the same field. The votes cite the record itself. For reports and trial results, a title alone cannot support a number.
2. The source is a publication or trial record with one mapped POLIS ID and at most one retained registration. Multiple identifiers can describe one trial, but the review cannot safely separate or reconcile all populations in those reports. Some provisional IDs address only a single citation. A single ID cannot establish an independent study.
3. No specific group conflict overrides that agreement. P0092 has groups with different exposures. The paper linked to P0101 covers two trials. The [correction record](../data/review/corrections.csv) and [population definitions](../catalog/populations.md) distinguish estimates, planned enrollment, receipt, repeated measurement and analysis.

Treat numeric answers in deposit records as descriptions to investigate. Deposits can repeat study-level results in their summaries. A reported total or a sample label cannot establish who contributed measured values. POLIS withholds deposit totals from the two participant fields until separate, source-specific support is available. It keeps the individuals’ measurements and any sample-to-label mapping out of Git.

## What changed

The earlier export had 75 records with at least one count. The first restriction withheld 14 of these records, including nine deposit records and five reports with several study or registration identifiers. The original [two readings and adjudications](../data/review/history/2026-12-26.14/denominators/readings.csv) remain intact. In the [audit CSV](../catalog/denominator-checks.csv), `received` and `repeated` are reviewer answers. Only `released_exposed` and `released_measured` carry the current export. A blank never encodes zero.

| Example | Why the count is withheld |
| --- | --- |
| [PMID 28595644](https://pubmed.ncbi.nlm.nih.gov/28595644/) | A profiling subset and overall trial enrollment refer to different stages. P0006 and P0020 have separate links to the report. See the [typed claims](../data/counts.csv). |
| [PMID 31088926](https://pubmed.ncbi.nlm.nih.gov/31088926/) and [PMID 42387215](https://pubmed.ncbi.nlm.nih.gov/42387215/) | Combined reports can cover several groups. The [overlap register](../data/overlaps.csv) also records shared participants. |
| [GSE74975](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE74975) and [GSE230494](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE230494) | Assignment and recruitment refer to the study. The [sample audit](../data/review/sample_sheets.csv) counts labels and repeat visits in the releases. The differences alone cannot identify missing people. |

The population check used excerpts selected for denominators. Its four definite pathway differences, mixed populations and unclear results are visible under `group_check` even when both number fields were blank. To restrict a descriptive analysis to records agreeing on exposure, select **Supported records** and **same pathway** in **Full review**. No count or filter establishes cohort independence, validates a person’s identity or grants permission to reuse data.

## Checks against earlier claims

An independent AI reviewer reproduced the first scope restriction at `e14ca5a`. Two apparent receipt counts also occur as analysis totals in the typed claims. One report gives conflicting trial numbers. These checks further restrict what the current table releases. The original votes and the original reported registration remain available.

| Report | Evidence and current treatment |
| --- | --- |
| [PMID 10204970](https://pubmed.ncbi.nlm.nih.gov/10204970/) | The indexed abstract describes 55 people. The [study report](https://doi.org/10.1097/00006842-199903000-00009), Methods, Subjects, page 176, distinguishes 75 enrolled from 55 with complete observations. See C068 and C069 in the [claim register](../data/counts.csv) and the [source correction](../data/review/corrections.csv). Withhold the receipt count. |
| [PMID 29362240](https://pmc.ncbi.nlm.nih.gov/articles/PMC5784259/) | The [related-report register](../data/review/related_reports.csv) identifies an antibody subset. The [parent report](https://pubmed.ncbi.nlm.nih.gov/27094330/) distinguishes 74 enrolled, 71 challenged and 65 analyzed in Figure 1. See C081, C082 and C033. Withhold 65 as receipt. Retain 65 only as the repeated-measurement count in this report, with its [specific locators](../catalog/denominator-checks.csv). |
| [PMID 35759279](https://pubmed.ncbi.nlm.nih.gov/35759279/) | The registration line gives `NCT04204493`. The [methods section](https://pmc.ncbi.nlm.nih.gov/articles/PMC9384446/) and [registry record](https://clinicaltrials.gov/study/NCT04204993) give `NCT04204993`. Keep the two identifiers separate, flag the discrepancy and withhold both counts of 20. The 20 enrolled in C018 do not independently establish either field. |

For each single-study record, compare the earlier receipt count with the observed, single-study [typed claims](../data/counts.csv). A match to an analysis count without a matching exposure count triggers a hold. This is a conservative check for ambiguity. It cannot establish identity from matching numbers. Different reports may use different subgroups. Withhold both fields when reported and linked trial identifiers are disjoint. More than one retained identifier still triggers the earlier rule.

`id_scope` identifies provisional single-record addresses. `linked_registrations` comes from the curated links and focused report groups. `registrations` preserves the retained reading. `shared_registrations` lists trial identifiers shared with at least one other active included record. `analysis_claims` gives the claim codes behind a potential subset hold. `count_warning` is a reading aid in the exports. A warning about overlap does not prove duplication. A blank warning does not prove independence. For example, [PMID 39589151](https://pubmed.ncbi.nlm.nih.gov/39589151/) and [PMID 40778160](https://pubmed.ncbi.nlm.nih.gov/40778160/) describe different report populations linked to one registration. Never add these counts.
