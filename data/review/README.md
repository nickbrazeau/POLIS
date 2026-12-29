# How POLIS reviews the evidence

The [transcriptomic lock](history/2026-12-28.2/rna/freeze.json) covers processed expression, source-relative missingness, peer diagnostics and visit coverage. The [working plan](history/2026-12-28.2/rna/design.json) records the two clarifications made after inspecting the profiles. Only aggregates are included.

The [28 December shortlist](history/2026-12-28.1/quality/freeze.json) fixes the decisions, input digests and aggregate checks for every appraised outcome. The [study guide](../../catalog/quality-lock.md) separates verification priorities from support for analysis.

The [Duke review](history/2026-12-27.7/duke/audit.json) distinguishes explicit and inferred titer units, matching reported hours and unverified timestamps. Its [archive](history/2026-12-27.7/duke/freeze.json) pins earlier evidence and the new clinical sources. Participant rows stay private.

The [Walters measurement review](history/2026-12-27.6/measurement/audit.json) separates the published qPCR scale, observed workbook entries, readings of the figures and unresolved zero codes. Its [source index](history/2026-12-27.6/measurement/sources.csv) corrects the older figure locator to Figure S6. The previous archive remains available for exact replay.

The [Walters and FLU010 follow-up](history/2026-12-27.5/visits/freeze.json) checks participant-day linkage separately from exact specimen timing. It adds [study updates](history/2026-12-27.5/visits/studies.csv), [resource updates](history/2026-12-27.5/visits/findings.csv) and [counts by day](../../catalog/walters-days.csv). The earlier screen and outcome appraisals retain their original scope.

The [clinical linkage archive](history/2026-12-27.4/linkage/freeze.json) records screening evidence, data file digests and aggregate counts. [Methods and limits](../../docs/linkage.md) explain why links to an episode, a scheduled visit and a simultaneous specimen are different. [Search each record](../../catalog/linkage.html) without retrieving participant data.

The [outcome review](../../docs/bias-audit.md) has a [separate archive](history/2026-12-27.3/bias/freeze.json) and a [later FLU010 assessment](history/2026-12-27.3/bias/supplement/set6/final.json). Use the [current outcome table](../../catalog/risk-of-bias.csv) for selected groups and bias judgments. Earlier review ledgers retain their original denominators and classifications.

This folder is the **audit trail** for the public [study catalog](../studies.csv). It connects searches, citations, registrations and deposits to the claims in [data](../README.md). It also records the questions still open. The folder contains public metadata and aggregate checks. Reviewer worksheets, downloaded article text and participant data are kept out of the repository.

## Which search is current?

The current [48 queries](history/2026-12-26.29/search/queries.csv) retain the original searches and include `vt1` and `vt2`. The [identifier table](history/2026-12-26.29/search/hits.csv), [first capture](history/2026-12-26.29/search/run.json) and [repeat](history/2026-12-26.29/search/replication.json) describe the expanded search. [Screening provenance](../../catalog/search-screening.csv) links every identifier to one of two existing review ledgers. The original [46 queries](queries.csv), [hits](hits.csv) and [run](run.json) remain the main review baseline. The snapshot records these separately as `expanded_search_version` and `search_version`.

The [second external test](../../catalog/expanded-benchmark.md) has its own [reviewer assignments](history/2026-12-26.29/validation/reviewers.csv), [sources](history/2026-12-26.29/validation/sources.csv), [masked readings](history/2026-12-26.29/validation/readings.csv), [decision freeze](history/2026-12-26.29/validation/freeze.json), [scores](history/2026-12-26.29/evaluation/fresh-expanded.json) and [diagnostics](history/2026-12-26.29/diagnostics/clauses.json). The test informs the follow-up list. It never supplies a search match or alters an earlier decision.

The [third test](../../catalog/citation-benchmark.md) is indexed by `citation_search_version` under [2026-12-26.30](history/2026-12-26.30/validation/plan.json). The [plan](history/2026-12-26.30/validation/strategy-lock.json), [first and repeat receipts](history/2026-12-26.30/tracing/comparison.json), [workload](history/2026-12-26.30/tracing/workload.json), [source register](history/2026-12-26.30/validation/sources.csv), [assignment](history/2026-12-26.30/validation/assignment.json) and [decision freeze](history/2026-12-26.30/validation/freeze.json) precede matching. Reading finished on 27 December. [Baseline](history/2026-12-26.30/evaluation/baseline.json), [traced](history/2026-12-26.30/evaluation/traced.json) and [two-seed](history/2026-12-26.30/evaluation/two-seeds.json) scores use that one panel. The [identity audit](../../docs/citation-audit.md) describes one post-score alias correction. Private passages stay outside Git.

## Who reads the records?

AI agents do, under [protocol 1.4](../../docs/protocol.md#independent-screening). **No person has checked their decisions.** [reviewers.csv](reviewers.csv) lists each agent with its provider, model, settings, role and instructions.

1. **Titles and summaries.** Two agents read every record with text. Two more assessments covered each of the remaining 1,999 records. [title_screen.csv](title_screen.csv) holds all four answers and the outcome. A record is excluded only when both agents of one reading rule it out.
2. **Full evidence.** Two agents assessed each of the 1,488 remaining records separately. A third agent settled differences. Each eligibility vote is one row in [decisions.csv](decisions.csv).
3. **Second round.** All 591 records initially tagged as assigned vaccination with conventional outcomes received the [same review](../../docs/review-extension.md) as the first 897. The `later` code describes the historical first round only. A reopened vaccine record reappears in the active worksheet.

4. **Post hoc eligibility checks.** The [separate archive](history/2026-12-26.9/checks/readings.csv) covers 109 selected records, with two readers and an adjudicator for the seven differences. These additional readers are listed [separately](history/2026-12-26.9/checks/reviewers.csv). The [initial filter](../../catalog/retained-records.csv) preserves this earlier stage, including records later suspended. See the [comparison](../../catalog/rechecks.md) for the original totals. Use [confirmed records](../../catalog/confirmed-records.csv) for descriptive summaries and check [publication notices](../../catalog/publication-status.md) before reuse.

5. **Stricter evidence and population checks.** [Confirmation](../../catalog/confirmation.md) and [denominator readings](../../catalog/denominator-checks.md) test the available support for particular statements. A later reading can restrict what the catalog displays. The original decisions remain available for audit.

6. **Additional bibliography.** [Earlier reference pairs](history/2026-12-26.18/reference/readings.csv) and [new pairs and adjudications](history/2026-12-26.21/supplementary/readings.csv) are separate from the main ledger. The [crosswalk](../../catalog/additional-screening.csv) preserves both assessments of any publication with two sources. See [how to read a result](../../docs/additional-records.md#reading-the-decisions).

7. **Controlled infection and sequential evidence.** The [phase report](../../catalog/phase-review.md) and [archived readings](history/2026-12-26.22/phases/readings.csv) distinguish evidence after each event. [Later publication checks](history/2026-12-26.22/publication-check/unlinked.csv) retain notices without a linked PMID.

8. **Within-person evidence.** The [repetition review](../../catalog/repeat-evidence.md) asks a narrower question about the same host measure in the same people. The [ID index](../../catalog/controlled-index.md) groups related records. The [workbook check](../../catalog/symptom-coverage.md) distinguishes two listings from the single source file.

9. **New material for unresolved records.** The [worklist](../../catalog/unresolved-evidence.csv) preserves the earlier status, later evidence and current status. The [response comparison](history/2026-12-26.28/replay/comparison.json) records a change in candidate order during a second retrieval. [New readings](../../catalog/later-readings.csv) can flag a record for further checking without changing an earlier vote.

For an overview of results and limitations, see the [executive summary](../../catalog/overview.md) and [work packages](../../docs/work-packages.md).

A decision applies to one database record. A study can have a paper, a registration and several deposits. People can [check or overturn any decision](../../CONTRIBUTING.md#check-or-overturn-a-decision).

## Reading the evidence behind a decision

[Findings and agreement](../../catalog/review-findings.md) reports the basis of each reading, including unavailable text. For one record, filter the [assessments](../../catalog/assessments.csv) by `database` and `identifier`. Use the same two fields in the [historical structured readings](history/2026-12-26.6/assessments/readings.csv) and [file index](history/2026-12-26.6/assessments/files.csv). A third opinion on facts alone has no eligibility vote. An included record can have its facts withheld. The [follow-up list](../../catalog/follow-up.csv) includes all such records, ambiguous decisions and missing evidence.

[Source links](history/2026-12-26.6/assessments/records.csv) keep the existing assignments and identify new report groups and individual sources. See [how identifiers work](../../catalog/review-findings.md#what-does-an-identifier-mean). The [field dictionary](../../docs/data-dictionary.md#full-evidence-records) describes the public columns.

## What screening.csv does

[screening.csv](../../catalog/screening.csv) is a **generated status report**, one row per database and identifier. Rebuild it with [the build script](../../scripts/build.py) after a validated change to the inputs. Do not enter votes there. The [title and summary answers](title_screen.csv) and the [vote ledger](decisions.csv) are the sources.

| Column | How to read it |
| --- | --- |
| `database` and `identifier` | Together these make the unique record key. Multiple queries that find the same key share one row. Other databases can use other identifiers for the same evidence. |
| `url` | A starting link to check the source. A URL does not prove access to the underlying files. |
| `route` | All ways this record entered the queue, such as a search, cited literature, a GEO citation or a release. |
| `query_ids` | Matches in [queries.csv](queries.csv). A blank cell indicates supplementary identification only. |
| `group` | What a record that advanced is about, judged on its title and summary. The names are explained in [title_screen.py](../../scripts/title_screen.py). |
| `stage` | `screen` when the title and summary settled the record, or `full` once it advanced. |
| `status` | `include`, `exclude`, `unclear` or `unavailable` for a settled record. `unreviewed`, `one_review` or `conflict` for work in progress. `later` for a record not assessed in this round. |
| `reason` | One ordered protocol reason for a resolved exclusion. |
| `duplicate_database` and `duplicate_identifier` | The retained record when the reason is `duplicate`. No cycles or chains. |

For example, [GSE52005](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE52005) was found by `geo1`, `geo2` and `vg1`. All three lead to one screening row. The [linked report](https://pubmed.ncbi.nlm.nih.gov/24495909/) has its own row. Their evidence is cross-referenced under [P0097](../../catalog/evidence.md#P0097). Neither the link nor an initial catalog entry counts as a decision.

The [23 December alias check](history/2026-12-23.1/pubmed-aliases.csv) compared the public DOIs and PMCIDs attached to every PubMed record in this queue. No alias pointed to two PMIDs. Some records have no alternate identifier. The check cannot tell whether different papers include the same participants.

## What else is in the folder?

| Purpose | Inputs and checks |
| --- | --- |
| Reconstruct a search | [Edition and source revisions](snapshot.json), [queries](queries.csv), [run and digests](run.json), [hits](hits.csv), [additional routes](additional.csv) and [past editions](history/2026-12-22.2/run.json). |
| Find relevant evidence | [Cited literature](bibliography.csv), [PMID, DOI and PMCID lookup](history/2026-12-23.1/pubmed-aliases.csv), [related publications](related_reports.csv), [full-text aliases](report_aliases.csv) and [publication notices](notices.csv). |
| Check the reading order | [Sample fields and counts](sample_sheets.csv), [report choices](shortlist.csv), [unlinked challenge leads](challenge_leads.csv) and [second reading totals](history/2026-12-25.1/focus.json). |
| Inspect decisions | [Registry triage](trials.csv) and [repository triage](repository_screen.csv) contain provisional curator notes. A row marked `Screened out` remains in the queue and can be reconsidered. The [title and summary answers](title_screen.csv) and the [votes on full evidence](decisions.csv) are the only sources of review decisions. |
| Revisit vaccine evidence | [Previous exclusions](reassessment.csv), [registry and GEO publication links](vaccine_links.csv), [assigned vaccine evidence](vaccine_evidence.csv) and the [amendment methods](../../docs/vaccination.md). |
| Check identity and denominators | [Former POLIS IDs](legacy_ids.csv), [registrations](registrations.csv), [groups](groups.csv), [report checks](report_checks.json) and [corrections](corrections.csv). |
| Verify public data descriptions | [GEO series](geo.csv), [field coverage](geo_fields.csv), [resource totals](resource_totals.csv), [metadata audit](metadata_audit.json) and [access evidence](access.csv). |
| Trace source credit | [HR-VILAGE source labels](hr_vilage.csv), [mixed series](hr_mixed.csv), [public Duke protocol links](dee_protocols.csv) and [aggregate pilot checks](pilot.csv). |

[Field dictionary](../../docs/data-dictionary.md) · [Review progress](../../catalog/review-progress.md) · [Search maintenance](../../docs/update.md)
