# When a participant count can appear in the catalog

**Post hoc export rule · 26 December 2026** · [Original reading instructions](denominator-review.md) · [Record-level audit](../catalog/denominator-checks.md) · [Earlier typed claims](../catalog/population-checks.md)

An independent AI reviewer examined the first export of the population audit at `5596980`. The reviewer found that agreement on a number and a pathway can hide a difference in which people the number describes. The new rule affects the presentation of those votes. It leaves every reading, eligibility decision and unresolved comparison in the archive.

## Rule

Use `exposed` and `measured` from the [current supported records](../catalog/confirmed-records.csv). A number must meet all the following conditions.

1. The record still qualifies in the [comparison](../catalog/confirmation.md). The count audit found the same assigned pathway. The earlier extraction and later reading agree exactly on the number in the same field. The votes cite the record itself. For reports and trial results, a title alone cannot support a number.
2. The source is a publication or trial record with one mapped POLIS ID and at most one retained registration. Multiple identifiers can describe one trial, but the review cannot safely separate or reconcile all populations in those reports. Some provisional IDs address only a single citation. A single ID cannot establish an independent study.
3. No specific group conflict overrides that agreement. P0092 has groups with different exposures. The paper linked to P0101 covers two trials. The [correction record](../data/review/corrections.csv) and [population definitions](../catalog/populations.md) distinguish estimates, planned enrollment, receipt, repeated measurement and analysis.

Treat numeric answers in deposit records as descriptions to investigate. Deposits can repeat study-level results in their summaries. A reported total or a sample label cannot establish who contributed measured values. POLIS withholds deposit totals from the two participant fields until separate, source-specific support is available. It keeps the individuals’ measurements and any sample-to-label mapping out of Git.

## What changed

The earlier export had 75 records with at least one count. The rule withholds 14 of these records, including nine deposit records and five reports with several study or registration identifiers. The original [two readings and adjudications](../data/review/history/2026-12-26.14/denominators/readings.csv) remain intact. In the [audit CSV](../catalog/denominator-checks.csv), `received` and `repeated` are reviewer answers. Only `released_exposed` and `released_measured` carry the current export. A blank never encodes zero.

| Example | Why the count is withheld |
| --- | --- |
| [PMID 28595644](https://pubmed.ncbi.nlm.nih.gov/28595644/) | A profiling subset and overall trial enrollment refer to different stages. P0006 and P0020 have separate links to the report. See the [typed claims](../data/counts.csv). |
| [PMID 31088926](https://pubmed.ncbi.nlm.nih.gov/31088926/) and [PMID 42387215](https://pubmed.ncbi.nlm.nih.gov/42387215/) | Combined reports can cover several groups. The [overlap register](../data/overlaps.csv) also records shared participants. |
| [GSE74975](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE74975) and [GSE230494](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE230494) | Assignment and recruitment refer to the study. The [sample audit](../data/review/sample_sheets.csv) counts labels and repeat visits in the releases. The differences alone cannot identify missing people. |

The population check used excerpts selected for denominators. Its four definite pathway differences, mixed populations and unclear results are visible under `group_check` even when both number fields were blank. To restrict a descriptive analysis to records agreeing on exposure, select **Supported records** and **same pathway** in **Full review**. No count or filter establishes cohort independence, validates a person’s identity or grants permission to reuse data.
