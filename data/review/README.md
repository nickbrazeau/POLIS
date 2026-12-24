# How POLIS reviews the evidence

This folder is the **audit trail** for the public [study catalog](../studies.csv). It connects searches, citations, registrations and deposits to the claims in [data](../README.md). It also records the questions still open. The folder contains public metadata and aggregate checks. Reviewer worksheets, downloaded article text and participant data are kept out of the repository.

## Does someone read every record?

**Every queued identifier needs an initial decision under the current POLIS protocol.** Nobody needs to read thousands of full papers. Divide the work among pairs of reviewers. They start with a title and abstract, registration summary, repository description or other short source. Advance records that appear relevant or remain uncertain. When a description is missing, follow the source or advance it. Missing text is never an exclusion reason.

The [live workload](../../catalog/review-progress.md#what-needs-a-human-reading) distinguishes records, outstanding readings and disagreements. For the 23 December 2026 edition, 5,107 query matches collapsed to 3,709 unique database–identifier pairs. Other routes added 260 records. The **3,969 initial records** include 3,125 PubMed citations, 250 ClinicalTrials.gov registrations, 346 GEO series and 248 other records. Under dual screening this is **7,938 initial readings** split across the team. The number requiring full assessment is unknown. No independent votes have been recorded for this edition.

[POLIS protocol 1.1](../../docs/protocol.md#independent-screening) uses two independent people for both stages and a distinct third person to resolve disagreements. The [Cochrane Handbook, chapter 4, section 4.6](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-04) permits a single initial title and abstract screen and calls for independent assessment by two people at final eligibility. Using one initial reader would be a prospective change to POLIS. Define which source types it covers, how uncertain cases advance, how to check for missed studies and when to repeat screening before changing the software or the protocol.

A [proposed amendment](../../docs/ai-screening.md) would change who does the first reading. Two AI readers have read the queue for this edition. Under the proposal each human reader would first read **1,199 records** without seeing an AI answer, in place of 3,969. The 1,199 are the 799 records that the AI readers could not settle or that a safeguard held back, and two random samples that check the answers they agreed on. About 200 further readings follow the audit. If the check on the AI exclusions fails, each reader reads 2,864 in all. The proposal is not in effect. No AI answer is a vote. Every record counts as unreviewed until the review owner adopts the change and the audit is complete.

### A practical way to share the work

1. **Calibrate first.** Use the [practice instructions](../../CONTRIBUTING.md#prepare-local-review-material) for a separate round of 100 records. Resolve rule ambiguities before formal assessment. Practice decisions do not carry forward.
2. **Allocate one pair per batch.** For this edition, 40 batches give nine batches of 100 records and 31 of 99. A pair receives the same identifiers in separate worksheets. Different pairs can cover different batches. One person can cover several batches. Keep the edition and number of batches fixed.
3. **Work independently.** Each person receives a blank worksheet, the protocol and neutral source material. Preliminary classifications, other votes and catalog interpretations stay out of the worksheet. Record the source URL, a precise locator and the decision date. Use one primary reason for an exclusion.
4. **Reconcile.** A second-stage worksheet only includes records that advanced. A separate adjudicator sees unresolved disagreements. Record inaccessible or ambiguous evidence explicitly and keep it pending. Software can deduplicate exact identifiers and prepare worksheets. It cannot sign a vote or determine eligibility.
5. **Link reports before counting studies.** An article, registration and GEO series can describe one trial while contributing different evidence. Use `duplicate` only for the same evidence item and give its retained identifier. Check study families and participants separately.

From the repository root, the following example exports the first batch to two different files. `R01` and `R02` illustrate distinct reviewer codes. Assign them to consenting people through the review process. Use `2/40` through `40/40` for the rest. Omit `--material .work/neutral.csv` for link-only sheets.

```sh
python3 scripts/materials.py .work/neutral.csv
python3 scripts/screening.py export .work/b01-A.csv --batch 1/40 --reviewer R01 --material .work/neutral.csv
python3 scripts/screening.py export .work/b01-B.csv --batch 1/40 --reviewer R02 --material .work/neutral.csv
```

Batches are assigned by cycling through sorted database and identifier pairs **before** removing completed work. The same identifier stays in the same batch across stages within a fixed edition. Changing editions or the number of batches can change membership. Keep assignment logs private. See [merging and reopening instructions](../../CONTRIBUTING.md).

## What screening.csv does

[screening.csv](../../catalog/screening.csv) is a **generated status report**, one row per database and identifier. Rebuild it with [the build script](../../scripts/build.py) after a validated change to the inputs. Do not enter votes there. The [decision ledger](decisions.csv) holds the individual reviewer and adjudicator decisions. A header-only ledger means the independent review has yet to begin.

| Column | How to read it |
| --- | --- |
| `database` and `identifier` | Together these make the unique record key. Multiple queries that find the same key share one row. Other databases can use other identifiers for the same evidence. |
| `url` | A starting link to check the source. A URL does not prove access to the underlying files. |
| `route` | All ways this record entered the queue, such as a search, cited literature, a GEO citation or a release. |
| `query_ids` | Matches in [queries.csv](queries.csv). A blank cell indicates supplementary identification only. |
| `stage` | `screen` for initial assessment or `full` for the full evidence after advancement. |
| `status` | `unreviewed`, `one_review` or `conflict` describe work in progress. Resolved initial advancement switches the row to `full`. Resolved outcomes can be `include` or `exclude`. `unavailable` and `unclear` remain pending. |
| `reason` | One ordered protocol reason for a resolved exclusion. |
| `duplicate_database` and `duplicate_identifier` | The retained record when the reason is `duplicate`. No cycles or chains. |

For example, [GSE52005](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE52005) was found by `geo1`, `geo2` and `vg1`. All three lead to one screening row. The [linked report](https://pubmed.ncbi.nlm.nih.gov/24495909/) has its own row. Their evidence is cross-referenced under [P0097](../../catalog/evidence.md#P0097). Neither the link nor an initial catalog entry supplies a reviewer decision.

The [23 December alias check](history/2026-12-23.1/pubmed-aliases.csv) compared the public DOIs and PMCIDs attached to every PubMed record in this queue. No alias pointed to two PMIDs. Some records have no alternate identifier. The check cannot tell whether different papers include the same participants.

## What else is in the folder?

| Purpose | Inputs and checks |
| --- | --- |
| Reconstruct a search | [Edition and source revisions](snapshot.json), [queries](queries.csv), [run and digests](run.json), [hits](hits.csv), [additional routes](additional.csv) and [past editions](history/2026-12-22.2/run.json). |
| Find relevant evidence | [Cited literature](bibliography.csv), [PMID, DOI and PMCID lookup](history/2026-12-23.1/pubmed-aliases.csv), [related publications](related_reports.csv), [full-text aliases](report_aliases.csv) and [publication notices](notices.csv). |
| Inspect decisions | [Registry triage](trials.csv) and [repository triage](repository_screen.csv) contain provisional curator notes. Even a row marked `Screened out` still enters independent screening. [Reviewer decisions](decisions.csv) are the only source of formal votes. |
| Revisit vaccine evidence | [Previous exclusions](reassessment.csv), [registry and GEO publication links](vaccine_links.csv), [assigned vaccine evidence](vaccine_evidence.csv) and the [amendment methods](../../docs/vaccination.md). |
| Check identity and denominators | [Former POLIS IDs](legacy_ids.csv), [registrations](registrations.csv), [groups](groups.csv), [report checks](report_checks.json) and [corrections](corrections.csv). |
| Verify public data descriptions | [GEO series](geo.csv), [field coverage](geo_fields.csv), [resource totals](resource_totals.csv), [metadata audit](metadata_audit.json) and [access evidence](access.csv). |
| Trace source credit | [HR-VILAGE source labels](hr_vilage.csv), [mixed series](hr_mixed.csv), [public Duke protocol links](dee_protocols.csv) and [aggregate pilot checks](pilot.csv). |

[Field dictionary](../../docs/data-dictionary.md) · [Review progress](../../catalog/review-progress.md) · [Search maintenance](../../docs/update.md)
